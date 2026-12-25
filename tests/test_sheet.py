from argparse import Namespace
import json

import pytest

import main as m


@pytest.fixture
def sample():
    questions = [m.Question(题号=f"M00{i}-S001", 自然语言输入=f"样本{i}") for i in (1, 2)]
    sheet = m.Sheet(选手名称="测试", 参赛包编号="pkg-test", 答案=[
        m.Entry(题号=q.题号, 查询语句="") for q in questions])
    return questions, sheet


@pytest.mark.parametrize("bad", ["missing", "duplicate", "unknown", "wrong_package"])
def test_mismatch(sample, bad):
    q, t = sample
    s = t.model_copy(deep=True)
    if bad == "missing":
        s.答案.pop()
    elif bad == "duplicate":
        s.答案[1].题号 = s.答案[0].题号
    elif bad == "unknown":
        s.答案[0].题号 = "M999-S999"
    else:
        s.参赛包编号 = "pkg-other"
    with pytest.raises(ValueError):
        m.report(q, t, s)


@pytest.mark.parametrize("bad", ["", " ", "a\nb", m.INVALID + "。", "~~~".replace("~", chr(96))])
def test_bad_answer(sample, bad):
    q, s = sample
    s.答案[0].查询语句 = bad
    s.答案[1].查询语句 = m.INVALID
    assert not m.report(q, s, s)["允许导出"]


def test_size_and_name(sample, monkeypatch):
    q, s = sample
    for entry in s.答案:
        entry.查询语句 = m.INVALID
    s.选手名称 = " "
    assert not m.report(q, s, s)["允许导出"]
    s.选手名称 = "测试"
    assert m.report(q, s, s)["允许导出"]
    monkeypatch.setattr(m, "LIMIT", 5)
    assert m.report(q, s, s)["超限"]


def test_roundtrip(sample, tmp_path, monkeypatch):
    q, s = sample
    source = tmp_path / "source"
    m.save(source / "题目.json", [item.model_dump() for item in q])
    m.save(source / "答案模板.json", s.model_dump())
    (source / "参赛包.txt").write_text("pkg-test", encoding="utf-8-sig")
    target = tmp_path / "outputs" / "答案.json"

    def call(action):
        return m.run(tmp_path, Namespace(action=action, folder=source, id=None,
                                         all=False, name="测试"))

    call("init")
    with pytest.raises(ValueError):
        call("init")
    raw = r'样本"一"\二'
    values = iter([raw, "/quit", "/no"])
    monkeypatch.setattr("builtins.input", lambda _: next(values))
    call("review")
    assert call("check") == 1
    with pytest.raises(ValueError):
        call("export")
    assert not target.exists()
    call("review")
    assert call("check") == 0
    call("export")
    rows = json.loads(target.read_text(encoding="utf-8"))["答案"]
    assert [row["查询语句"] for row in rows] == [raw, m.INVALID]
