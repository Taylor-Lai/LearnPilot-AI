import json

from backend.app.services.tutor_entailment import apply_review, build_reviews


def test_claims_are_reviewed_against_their_own_quote_and_kept_citations_renumbered():
    candidate = {
        "grounded": True,
        "answer": "曝光时间：27秒 [1]\n\n标记：蓝旗 [2]\n\n资料未说明：演出日期。",
        "evidence": [
            {"citation_id": 1, "snippet": "定格27秒。", "title": "场记"},
            {"citation_id": 2, "snippet": "以蓝旗为标记。", "title": "场记"},
        ],
    }
    review = build_reviews("摄像机曝光多久，使用什么标记？", candidate)
    submitted = [json.loads(prompt.rsplit("\n", 1)[1]) for _, prompt in review]
    assert submitted[0]["quote"] == "定格27秒。"
    assert submitted[1]["quote"] == "以蓝旗为标记。"
    result = apply_review(
        candidate,
        {
            "decisions": [
                {"id": 1, "requested": True, "entailed": False},
                {"id": 2, "requested": True, "entailed": True},
                {"id": 3, "requested": False, "entailed": False},
            ]
        },
    )
    assert result["answer"] == "标记：蓝旗 [1]\n\n未能从对应原文确认：曝光时间。"
    assert result["evidence"] == [{**candidate["evidence"][1], "citation_id": 1}]


def test_unavailable_or_all_negative_review_cannot_mark_answer_as_sourced():
    candidate = {"grounded": True, "answer": "天数：12 [1]", "evidence": [{"snippet": "12支", "citation_id": 1}]}
    for review in (None, {"decisions": []}, {"decisions": [{"id": 1, "requested": True, "entailed": "true"}]}):
        rejected = apply_review(candidate, review)
        assert rejected["grounded"] is False and not rejected["evidence"]


def test_mislabeled_measurement_cannot_be_approved_by_a_positive_model_vote():
    candidate = {
        "grounded": True,
        "answer": "响应时长：28秒 [1]",
        "evidence": [{"citation_id": 1, "snippet": "采样持续28秒。"}],
    }
    positive = {"decisions": [{"id": 1, "requested": True, "entailed": True}]}
    result = apply_review(candidate, positive, "这次测得的响应时长是多少毫秒？")
    assert not result["grounded"] and not result["evidence"]


def test_explicit_missing_question_is_preserved_even_when_review_overlooks_it():
    candidate = {
        "grounded": True,
        "answer": "edition：green [1]\n\n资料未说明：retail price。",
        "evidence": [{"citation_id": 1, "snippet": "This is the green edition."}],
    }
    review = {
        "decisions": [
            {"id": 1, "requested": True, "entailed": True},
            {"id": 2, "requested": False, "entailed": False},
        ]
    }
    result = apply_review(candidate, review, "What is the edition and retail price?")
    assert result["answer"] == candidate["answer"]


def test_unsupported_paraphrase_is_identified_even_when_a_sibling_shares_its_citation():
    candidate = {
        "grounded": True,
        "answer": "几种颜色：两种 [1]\n\n面积：红色 [1]",
        "evidence": [{"citation_id": 1, "snippet": "有红色和青色两种颜色。"}],
    }
    review = {
        "decisions": [
            {"id": 1, "requested": True, "entailed": True},
            {"id": 2, "requested": True, "entailed": False},
        ]
    }
    result = apply_review(candidate, review, "展品有几种颜色？面积是多少？")
    assert "面积：红色" not in result["answer"]
    assert "未能从对应原文确认：面积。" in result["answer"]
