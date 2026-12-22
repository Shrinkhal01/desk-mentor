"""Turns text with code in it into words that a voice can say.

Example: "Try arr[i] when i <= 5." becomes
         "Try arr at i when i less than or equal to five."
"""

import re

SIGNS = [  # long signs first, so "<=" is not read as "<" and "="
    ("<=", " less than or equal to "), (">=", " greater than or equal to "),
    ("==", " double equals "), ("!=", " not equal to "), ("+=", " plus equals "),
    ("-=", " minus equals "), ("->", " to "), ("&&", " and "), ("||", " or "),
    ("++", " plus plus "), ("--", " minus minus "), ("=", " equals "), ("<", " less than "),
    (">", " greater than "), ("+", " plus "), ("*", " times "), ("&", " and "), ("_", " "),
]
SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
         "fifteen sixteen seventeen eighteen nineteen").split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()


def say_number(number):
    if number < 20:
        return SMALL[number]
    if number < 100:
        rest = "" if number % 10 == 0 else " " + SMALL[number % 10]
        return TENS[number // 10] + rest
    for size, name in ((1_000_000, "million"), (1000, "thousand"), (100, "hundred")):
        if size <= number < 1_000_000_000:
            rest = "" if number % size == 0 else " " + say_number(number % size)
            return f"{say_number(number // size)} {name}{rest}"
    return " ".join(SMALL[int(digit)] for digit in str(number))


def say_minus(sentence):
    """In code, " - " means minus. In normal text it is only a short pause."""
    is_code = re.search(r"[=<>+*/(\[]", sentence)
    return sentence.replace(" - ", " minus " if is_code else ", ")


def say_signs(text):
    """Replace the signs of code with words."""
    text = text.replace("’", "'").replace(" – ", " - ").replace(" — ", " - ")
    text = text.replace("C#", "C sharp")
    text = re.sub(r"(\w) - (?=\d)", r"\1 minus ", text)                 # mid - 1
    text = re.sub(r"\b(\w) - (?=\w\b)", r"\1 minus ", text)             # a - b
    sentences = re.split(r"(?<=[.?!]) ", text)
    text = " ".join(say_minus(sentence) for sentence in sentences)
    text = re.sub(r"(\d),(?=\d{3}\b)", r"\1", text)                     # 1,000
    text = re.sub(r"(\d)\.(?=\d)", r"\1 point ", text)                   # 2.5
    text = re.sub(r"\bO\(((?:[^()]|\([^()]*\))+)\)", r"O of \1", text)   # O(log n)
    text = re.sub(r" ?\^ ?2\b|²", " squared", text)                      # n^2
    text = re.sub(r" ?\^ ?", " to the power ", text)                     # 10^9
    while re.search(r"\w<[\w, ]+>", text):                               # List<Integer>
        text = re.sub(r"(\w)<([\w, ]+)>", r"\1 of \2", text)
    text = re.sub(r"(\w)\[([^\]]+)\]", r"\1 at \2", text)                # arr[i]
    text = re.sub(r"([A-Za-z_)])\.(?=[a-z_])", r"\1 dot ", text)         # a.length
    text = re.sub(r"([\w)])-(?=\d)", r"\1 minus ", text)                 # mid-1
    text = re.sub(r"(?<!\w)-(?=\d)", "minus ", text)                     # -1
    text = text.replace(" / ", " divided by ").replace(" % ", " mod ")
    text = text.replace("%", " percent ")
    text = re.sub(r"!(?=[a-z(])", "not ", text)                          # !found
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)                     # leftChild
    for sign, words in SIGNS:
        text = text.replace(sign, words)
    text = re.sub(r"(\w)-(?=\w)", r"\1 ", text)                          # off-by-one
    text = re.sub(r"[^\w\s.,!?;:']", " ", text)                          # brackets and quotes
    return tidy_spaces(text)


def tidy_spaces(text):
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" (?=[.,!?;:])", "", text).strip()


def say_word(word, known_words):
    """The voice skips words it does not know, so change every unknown word."""
    small = word.lower()
    if word.isdigit():
        return say_number(int(word))
    if small in known_words:
        return word
    for cut in range(len(small) - 2, 2, -1):  # typeerror -> type error
        if small[:cut] in known_words and small[cut:] in known_words:
            return small[:cut] + " " + small[cut:]
    return " ".join(word.replace("'", ""))  # BFS -> B F S


def make_speakable(text, known_words):
    def change(match):
        return f" {say_word(match.group(), known_words)} "

    return tidy_spaces(re.sub(r"[A-Za-z][A-Za-z']*|\d+", change, say_signs(text)))
