import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import app
from backend.app.services.vector_index import GENERIC_TERM_WEIGHT, hybrid_index

client = TestClient(app)

RESULT_FIELDS = {"paper_id", "title", "authors", "publication_year", "venue", "methodology_summary",
                 "datasets_used", "paper_type", "relevance_score", "pdf_url"}


def search(query="", **filters):
    response = client.post("/api/research/search", json={"query": query, **filters})
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------- topic check
@pytest.mark.parametrize("query", [
    "healthcare disease detection",
    "crop disease detection with CNN",
    "fake news detection using machine learning",
    "deep learning for medical image segmentation",
    "sentiment analysis of tweets using deep learning",
    "quantum computing for drug discovery",
    "stock price prediction with LSTM",
])
def test_off_topic_query_returns_no_results(query):
    # Sharing generic words like "deep learning" or "detection" must not count as a match
    data = search(query)
    assert data["status"] == "no_match"
    assert data["results"] == []
    assert data["total"] == 0
    assert data["message"] == "No relevant papers found in this collection."


@pytest.mark.parametrize("query", [
    "CNN LSTM intrusion detection",
    "anomaly detection network traffic autoencoder",
    "zero-day attack detection",
    "federated learning",
    "DDoS detection in SDN",
])
def test_topic_query_finds_papers_directly(query):
    data = search(query)
    assert data["status"] == "matched"
    assert data["match_type"] == "topic"
    assert data["results"]


def test_topic_results_are_about_the_topic():
    # only title, abstract and keywords are searched, so the topic must appear there
    for r in search("federated learning")["results"]:
        if r["lower_match"]:
            continue
        p = hybrid_index.papers_cache[r["paper_id"]]
        text = f"{p['title']} {p['abstract']} {' '.join(p['keywords'])}".lower()
        assert "federated" in text, r["title"]


# ---------------------------------------------------------------- scoring
def above_minimum(query):
    return {pid for pid, s in hybrid_index.score_papers(query).items() if s >= settings.SEARCH_MIN_SCORE}


@pytest.mark.parametrize("query", ["network intrusion detection", "IoT intrusion detection",
                                   "lightweight intrusion detection for edge devices", "federated learning"])
def test_all_strong_matches_are_shown_then_lower_matches_fill_up_to_the_limit(query):
    data = search(query)
    strong = above_minimum(query)
    shown = [r["paper_id"] for r in data["results"]]
    # every paper at or above the minimum is shown, never cut by the limit
    assert {r["paper_id"] for r in data["results"] if not r["lower_match"]} == strong
    # lower matches only fill the list up to SEARCH_MAX_RESULTS
    assert len(shown) == max(len(strong), settings.SEARCH_MAX_RESULTS)
    scores = [r["relevance_score"] for r in data["results"]]
    assert data["min_score"] == settings.SEARCH_MIN_SCORE
    assert scores == sorted(scores, reverse=True)
    assert all(r["lower_match"] == (r["paper_id"] not in strong) for r in data["results"])


def test_broad_query_with_more_strong_matches_than_the_limit_has_no_lower_matches():
    data = search("IoT intrusion detection")
    assert data["total"] > settings.SEARCH_MAX_RESULTS
    assert not any(r["lower_match"] for r in data["results"])
    assert data["message"] == f"{data['total']} papers match this topic."


def test_weak_papers_are_shown_as_lower_matches_after_the_strong_ones():
    # few papers pass 0.40 for this query; it used to return only those
    query = "lightweight intrusion detection for edge devices"
    data = search(query)
    assert data["status"] == "matched" and data["total"] == settings.SEARCH_MAX_RESULTS
    flags = [r["lower_match"] for r in data["results"]]
    assert not flags[0] and any(flags)
    assert flags == sorted(flags)  # every strong match comes before every lower match
    strong = sum(1 for f in flags if not f)
    assert data["message"] == f"{strong} papers match this topic, followed by {settings.SEARCH_MAX_RESULTS - strong} lower matches."
    # the strong matches are exactly the papers at or above the minimum
    scores = hybrid_index.score_papers(query)
    above = {pid for pid, s in scores.items() if round(s, 4) >= settings.SEARCH_MIN_SCORE}
    assert {r["paper_id"] for r in data["results"] if not r["lower_match"]} == above


def test_rejection_depends_only_on_the_best_paper_score():
    found = hybrid_index.search("lightweight intrusion detection for edge devices", min_score=settings.SEARCH_MIN_SCORE)
    best = found["results"][0][1]
    # a minimum just above the best paper rejects the query; just at it, the query is accepted with a full list
    assert hybrid_index.search("lightweight intrusion detection for edge devices", min_score=best + 0.001)["match_type"] == "none"
    kept = hybrid_index.search("lightweight intrusion detection for edge devices", min_score=best, max_results=5)
    assert kept["match_type"] == "topic" and len(kept["results"]) == 5 and len(kept["lower_ids"]) == 4


def test_exact_title_counts_towards_the_result_limit():
    title = hybrid_index.papers_cache["paper_072"]["title"]
    data = search(title)
    assert data["results"][0]["exact_title_match"] and not data["results"][0]["lower_match"]
    assert data["total"] <= settings.SEARCH_MAX_RESULTS


def test_generic_research_words_weigh_little():
    for word in ("detection", "system", "model", "framework", "using", "based", "novel", "network"):
        assert hybrid_index._term_weight(word) == GENERIC_TERM_WEIGHT
    assert hybrid_index._term_weight("deep learning") == GENERIC_TERM_WEIGHT
    assert hybrid_index._term_weight("machine learning") == GENERIC_TERM_WEIGHT
    # "network" is generic alone, but a distinctive pair keeps its meaning through the other word
    assert hybrid_index._term_weight("federated") == 1.0
    assert hybrid_index._term_weight("zero day") == 1.0


def test_results_have_the_new_fields_and_no_evidence_sentence():
    r = search("zero-day attack detection")["results"][0]
    assert RESULT_FIELDS <= set(r)
    assert "evidence_references" not in r
    assert r["pdf_url"] == f"/api/papers/{r['paper_id']}/pdf"


# ---------------------------------------------------------------- titles and authors
def test_exact_title_comes_first_then_related_papers():
    title = "Towards DDoS attack detection using deep learning approach"
    data = search(title)
    assert data["match_type"] == "exact"
    assert data["results"][0]["title"] == title
    assert data["results"][0]["exact_title_match"] is True
    assert len(data["results"]) > 1
    assert all(not r["exact_title_match"] for r in data["results"][1:])
    assert all("ddos" in r["title"].lower() or "dos" in (r["methodology_summary"] or "").lower()
               for r in data["results"][1:4])


def test_misspelled_title_still_ranks_the_paper_first():
    data = search("Towards DDoS atack detecton using deep learning approach")
    assert data["results"][0]["title"] == "Towards DDoS attack detection using deep learning approach"


def test_author_name_as_query_lists_their_papers():
    data = search("Sarhan")
    assert data["match_type"] == "author"
    assert data["results"]
    assert all("sarhan" in r["authors"].lower() for r in data["results"])


# ---------------------------------------------------------------- filters
def test_year_filter():
    data = search("intrusion detection", year_from=2016, year_to=2019)
    assert data["results"]
    assert all(2016 <= r["publication_year"] <= 2019 for r in data["results"])
    # the filter only removes papers: the strong matches are the unfiltered papers above the minimum
    scores = hybrid_index.score_papers("intrusion detection")
    assert all(scores[r["paper_id"]] >= settings.SEARCH_MIN_SCORE - 1e-4
               for r in data["results"] if not r["lower_match"])


def test_author_filter_is_a_partial_name_match():
    data = search("", author="sarh")
    assert data["results"]
    assert all("sarh" in r["authors"].lower() for r in data["results"])


def test_dataset_filter():
    data = search("deep learning", dataset="UNSW-NB15")
    assert data["results"]
    assert all("UNSW-NB15" in r["datasets_used"] for r in data["results"])


def test_paper_type_filter():
    data = search("", paper_type="survey")
    assert data["results"]
    assert all(r["paper_type"] == "survey" for r in data["results"])


def test_empty_query_with_filters_browses_every_matching_paper():
    data = search("", year_from=2018, year_to=2018, sort="oldest")
    assert data["status"] == "matched" and data["match_type"] == "browse"
    expected = sum(1 for p in hybrid_index.papers_cache.values() if p["year"] == 2018)
    assert data["total"] == expected
    assert all(r["relevance_score"] is None for r in data["results"])


def test_filters_that_exclude_everything_return_no_results():
    data = search("zero-day attack detection", year_from=2016, year_to=2016, paper_type="dataset")
    assert data["status"] == "no_match"
    assert data["message"] == "No relevant papers found in this collection."


def test_sort_newest_and_oldest():
    newest = [r["publication_year"] for r in search("DDoS", sort="newest")["results"]]
    oldest = [r["publication_year"] for r in search("DDoS", sort="oldest")["results"]]
    assert newest == sorted(newest, reverse=True)
    assert oldest == sorted(oldest)
    assert sorted(newest) == sorted(oldest)


def test_invalid_year_range_is_rejected():
    response = client.post("/api/research/search", json={"query": "", "year_from": 2024, "year_to": 2018})
    assert response.status_code == 400


def test_filter_menu_values():
    response = client.get("/api/research/filters")
    assert response.status_code == 200
    data = response.json()
    years = [y["value"] for y in data["years"]]
    assert years == sorted(years) and min(years) >= 2016
    assert sum(y["count"] for y in data["years"]) == len(hybrid_index.papers_cache)
    datasets = {d["value"]: d["count"] for d in data["datasets"]}
    assert datasets["NSL-KDD"] > 0
    assert search("", dataset="NSL-KDD")["total"] == datasets["NSL-KDD"]
    assert [t["value"] for t in data["paper_types"]] == ["experimental", "survey", "dataset"]
    assert data["sort_options"] == ["relevance", "newest", "oldest"]


# ---------------------------------------------------------------- synonyms
def ids(query, **filters):
    """The query's strong matches (lower matches left out)."""
    return {r["paper_id"] for r in search(query, **filters)["results"] if not r["lower_match"]}


def test_zero_day_finds_papers_that_say_unknown_or_novel_attacks():
    found = ids("zero-day attack detection")
    # these list "Zero-day attacks" as a keyword or describe unknown / unseen attacks
    for pid in ("paper_034", "paper_076", "paper_092"):
        assert pid in found, pid
    assert ids("unknown attack detection") & found


def test_explainable_synonyms_find_the_same_papers():
    explainable = ids("explainable intrusion detection")
    assert explainable
    assert ids("XAI intrusion detection") & explainable
    assert ids("SHAP intrusion detection") & explainable


def test_iot_and_internet_of_things_are_the_same_topic():
    iot = ids("IoT intrusion detection")
    long_form = ids("Internet of Things intrusion detection")
    assert len(iot & long_form) >= 0.8 * max(len(iot), len(long_form))
    assert "paper_164" in iot  # IoMT (Internet of Medical Things) paper


def test_sdn_and_software_defined_networking_are_the_same_topic():
    assert ids("DDoS detection in SDN") & ids("DDoS detection in software-defined networking")


def test_survey_with_one_side_mention_ranks_below_papers_about_the_topic():
    # a general IDS survey that mentions federated learning in one abstract sentence is not a federated paper
    side = set(hybrid_index.side_mention_surveys("federated learning"))
    ids = [r["paper_id"] for r in search("federated learning")["results"] if not r["lower_match"]]
    assert "paper_032" in side and "paper_032" not in ids
    assert "paper_073" not in side and "paper_073" in ids  # a survey *about* federated learning stays


def test_result_snippets_never_open_with_a_dangling_reference():
    from backend.app.services.summary_fields import stands_alone
    for q in ["DDoS detection in SDN", "zero-day attack detection", "federated learning"]:
        for r in search(q)["results"]:
            assert r["snippet"], r["title"]
            assert stands_alone(r["snippet"]), r["snippet"][:80]
