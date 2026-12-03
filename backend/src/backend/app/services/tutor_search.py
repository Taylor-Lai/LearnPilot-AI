import re


def evidence_terms(question: str) -> list[str]:
    """Keep whole words and short CJK phrases when question and source phrase boundaries differ."""
    question = re.sub(
        r"请用例子讲解|请解释|请讲解|为什么|是什么|怎么|怎样|如何|什么|的作用|这份资料|课程材料",
        " ",
        question.casefold(),
    )
    cjk = r"[\u3400-\u9fff\u3040-\u30ff]+"
    phrases = re.findall(cjk, question)
    other_words = re.findall(r"[^\W_]+(?:[-'][^\W_]+)*", re.sub(cjk, " ", question))
    stop = {
        "the",
        "for",
        "explain",
        "from",
        "this",
        "that",
        "what",
        "how",
        "does",
        "are",
        "and",
        "can",
        "with",
        "please",
    }
    words = [word for word in other_words if len(word) >= 2 and word not in stop]
    words.extend(phrase for phrase in phrases if len(phrase) >= 2)
    # Keywords such as 钟琴 can occur inside uninterrupted Chinese text in both the question and notes.
    for width in (3, 2):
        for phrase in phrases:
            words.extend(phrase[i : i + width] for i in range(min(len(phrase) - width + 1, 14)))
    return list(dict.fromkeys(word[:80] for word in words))[:36]
