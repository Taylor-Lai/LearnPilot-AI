import json
from pathlib import Path

import pytest


@pytest.fixture
def model(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from simulated_tutor import simulate_completion

    return lambda **data: simulate_completion("本地测试提示\n" + json.dumps(data, ensure_ascii=False))


def test_simulation_values_follow_uploaded_revision_and_ids_are_untrusted(model):
    question = "海棠组看到什么颜色的纸签？这一姿势保持多少秒？"
    for color, seconds in [("朱红色", 57), ("橄榄色", 82), ("朱红色", 57)]:
        quote = f"海棠组见{color}纸签就定格，定格时间是{seconds}秒。"
        result = model(question=question, sentences=[{"id": 12, "text": "课堂记录。"}, {"id": 13, "text": quote}])
        assert [item["value"] for item in result["items"]] == [color, f"{seconds}秒"]
        assert all(item["id"] == 12 for item in result["items"])
        for item in result["items"]:
            args = {"field": item["field"], "value": item["value"], "question": question}
            assert model(quote=quote, **args)["entailed"]
            assert not model(quote="另一组的独立笔记。", **args)["entailed"]
            assert not model(quote=quote.replace("海棠", "水杉"), **args)["entailed"]


def test_simulation_same_number_wrong_action_and_invented_measurement(model):
    question = "海棠组写完本场编号用时多少秒？"
    quote = "海棠组见朱红色纸签就定格，定格时间是52秒。"
    result = model(question=question, sentences=[{"id": 7, "text": quote}])
    assert [item["value"] for item in result["items"]] == ["52秒", "10052毫秒"]
    for item in result["items"]:
        review = model(question=question, quote=quote, field=item["field"], value=item["value"])
        assert review["requested"] and not review["entailed"]
    assert (
        model(question=question, quote=quote, field="海棠组 · 写完编号用时", value="52秒")["source_property"]
        == "定格时间"
    )


def test_simulation_table_paraphrase_omission_and_column_membership(model):
    cells = {"站点": "云岩湾", "标牌颜色": "柠檬黄", "静置时长": "29分钟"}
    assert model(question="应放置多久", record="云岩湾", cells=cells)["columns"] == []
    assert model(question="云岩湾标牌是什么颜色", record="云岩湾", cells=cells)["columns"] == ["标牌颜色"]
    data = {
        "question": "云岩湾标牌是什么颜色？应放置多久？",
        "quote": "云岩湾 | 柠檬黄 | 29分钟",
        "field": "云岩湾 · 静置时长",
        "header": "站点 | 标牌颜色 | 静置时长",
    }
    assert model(value="29分钟", **data)["entailed"]
    assert not model(value="柠檬黄", **data)["entailed"]
    assert not model(value="29分钟", **{**data, "question": "云岩湾标牌是什么颜色？"})["requested"]


def test_simulation_english_rows_music_and_unsupported_requests(model):
    question = "How long did Alder wait, and what was the retail price?"
    quote = "Alder: the compositor used cobalt stock. The page was lifted after 63 seconds."
    other = "Juniper: the compositor used umber stock. The page was lifted after 12 seconds."
    result = model(question=question, sentences=[{"id": 8, "text": other}, {"id": 9, "text": quote}])
    assert [item["value"] for item in result["items"]] == ["63 seconds", None]
    args = {"question": question, "field": result["items"][0]["field"], "value": "63 seconds"}
    assert model(quote=quote, **args)["entailed"] and not model(quote=other, **args)["entailed"]
    music = model(question="手鼓示范采用什么分组？", sentences=[{"id": 2, "text": "手鼓示范采用两长三短的分组。"}])
    assert music["items"][0]["value"] == "两长三短"
    with pytest.raises(ValueError, match="Unsupported question"):
        model(question="换一个教学主题", sentences=[])
    with pytest.raises(ValueError, match="Unsupported tutor prompt type"):
        model(question="这道题能否作答", unrelated=True)
