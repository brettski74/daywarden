"""Parts of speech help (S049.1): four fixed lessons and their Try it sentences.

A **lesson part** is a row name that is ``noun``, ``verb``, ``adjective``, or
``adverb``, ignoring case and a trailing "s". A task's lessons are those for
the lesson parts among the rows its run shows. The parts of speech page puts
the Help button, the help page, and its script in from here.

The text is written with a small markup: ``{word}`` is an example word, shown
in blue, and ``*word*`` is a word talked about, shown in italics. Everything
else is escaped.

Try it marks clicks in the page. Each sentence names its target words, which
belong to the lesson's part, and its trap words, each with a reason. Every
other word gets the lesson's general reason. Nothing about Try it reaches the
server.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

from policy.parts_of_speech import entry_positions, segments, split_words
from policy.report import _e

NOUN, VERB, ADJECTIVE, ADVERB = "noun", "verb", "adjective", "adverb"
LESSON_PARTS = (NOUN, VERB, ADJECTIVE, ADVERB)
_MARKUP = re.compile(r"\{([^{}]+)\}|\*([^*]+)\*")


def lesson_part(name: object) -> str | None:
    """Return the lesson a row name stands for, ignoring case and a trailing "s", or None."""
    if not isinstance(name, str):
        return None
    folded = name.strip().casefold()
    if folded.endswith("s"):
        folded = folded[:-1]
    return folded if folded in LESSON_PARTS else None


def task_lessons(row_names: Iterable[str]) -> tuple[str, ...]:
    """Return the lessons for the lesson parts among ``row_names``, in the order noun, verb, adjective, adverb."""
    found = {lesson_part(name) for name in row_names}
    return tuple(part for part in LESSON_PARTS if part in found)


def markup(text: str) -> str:
    """Return ``text`` as HTML, with ``{word}`` in blue and ``*word*`` in italics."""
    out, at = [], 0
    for match in _MARKUP.finditer(text):
        out.append(_e(text[at : match.start()]))
        if match.group(1) is not None:
            out.append(f'<span class="blue">{_e(match.group(1))}</span>')
        else:
            out.append(f"<em>{_e(match.group(2))}</em>")
        at = match.end()
    out.append(_e(text[at:]))
    return "".join(out)


# Each lesson: title, its one-line meaning, its kinds (label, examples), its tests (question, example line or ""),
# its "Same word, different job" pairs (sentence, part), its general reason, and its Try it sentences.
# A Try it sentence is (text, targets, traps), each word as an entry such as "dry" or "dry[2]", with its reason.
LESSONS: Mapping[str, Mapping] = {
    NOUN: {
        "title": "Nouns",
        "plural": "nouns",
        "meaning": "A noun is a naming word. It names a person, an animal, a place, a thing, or even an idea or a feeling.",
        "kinds": (
            ("People", ("girl", "teacher", "grandma")),
            ("Animals", ("dog", "moose", "beaver")),
            ("Places", ("park", "kitchen", "school")),
            ("Things you can touch", ("ball", "mitten", "skate")),
            ("Groups", ("team", "family", "flock", "heap")),
            ("Times", ("morning", "week", "winter")),
            ("Ideas and feelings you can't touch", ("idea", "joy", "kindness", "birthday")),
            ("Names, which start with a capital letter", ("Mia", "Toronto", "Monday", "Thanksgiving")),
        ),
        "tests": (
            (
                "Can you put *the*, *a*, *an*, or *my* in front of it?",
                "“the {dog}”, “an {idea}”, and “my {birthday}” all work. "
                "“the {quickly}” ✗ sounds wrong.",
            ),
            ("Can there be more than one?", "{dog} → {dogs}, {box} → {boxes}, {child} → {children}"),
            ("Does it answer *who?* or *what?*", "The {puppy} chewed my mitten. What chewed? The {puppy}."),
            ("A clue: words ending in -ness, -ment, or -ship are often nouns.", "{kindness}, {payment}, {friendship}"),
        ),
        "pairs": (
            (("We {play} hockey.", VERB), ("We watched a {play}.", NOUN)),
            (("We had {fun}.", NOUN), ("It was a {fun} game.", ADJECTIVE)),
        ),
        "general": "Not a noun here. Try a test: can you put *the* or *a* in front of it?",
        "sentences": (
            (
                "Grandma knitted a red scarf for Leo.",
                (
                    ("Grandma", "The name of a person."),
                    ("scarf", "A thing, because “a scarf” fits."),
                    ("Leo", "The name of a person."),
                ),
                (
                    ("red", "It describes the scarf, so it is an adjective."),
                    ("knitted", "It is something Grandma did, so it is a verb."),
                ),
            ),
            (
                "Our team won the game in Toronto on Saturday.",
                (
                    ("team", "A group."),
                    ("game", "A thing, because “a game” fits."),
                    ("Toronto", "The name of a place."),
                    ("Saturday", "The name of a day."),
                ),
                (("won", "It is what the team did, so it is a verb."),),
            ),
            (
                "A flock of geese flew over the lake.",
                (
                    ("flock", "A group."),
                    ("geese", "Animals: more than one goose."),
                    ("lake", "A place."),
                ),
                (("flew", "It is what the geese did, so it is a verb."),),
            ),
            (
                "My brother had a great idea at breakfast.",
                (
                    ("brother", "A person."),
                    ("idea", "Something you can't touch, but “an idea” fits."),
                    ("breakfast", "A thing, because “the breakfast” fits."),
                ),
                (
                    ("great", "It describes the idea, so it is an adjective."),
                    ("had", "It is a having verb."),
                ),
            ),
            (
                "The children showed great kindness to the new girl.",
                (
                    ("children", "People: more than one child."),
                    ("kindness", "A feeling you can't touch, and it ends in -ness."),
                    ("girl", "A person."),
                ),
                (
                    ("great", "It describes a noun, so it is an adjective."),
                    ("new", "It describes a noun, so it is an adjective."),
                    ("showed", "It is a verb."),
                ),
            ),
        ),
    },
    VERB: {
        "title": "Verbs",
        "plural": "verbs",
        "meaning": "A verb tells what someone or something does, says, thinks, feels, or is. "
        "Not every verb is an action you can see.",
        "kinds": (
            ("Doing", ("run", "kick", "skate", "eat")),
            ("Saying", ("said", "shouted", "whispered", "asked")),
            ("Thinking and feeling", ("know", "think", "like", "love", "hope", "want")),
            ("Being and having", ("is", "am", "are", "was", "were", "seem", "has", "have")),
            ("Helpers that come before another verb, where both words are verbs", ("is running", "will skate", "can swim")),
        ),
        "tests": (
            (
                "Can you put *I*, *you*, *they*, or *it* in front of it?",
                "“I {skate}”, “they {know}”, and “it {is}” all work without needing anything else.",
            ),
            (
                "Does it change when it happened yesterday, or will happen tomorrow?",
                "{kick} → {kicked}, {run} → {ran}, {is} → {was}, {skate} → {will skate}",
            ),
            ("Does it answer *what is happening?* or *what did they do?*", ""),
        ),
        "pairs": (
            (("{Dry} the dishes.", VERB), ("Use a {dry} towel.", ADJECTIVE)),
            (("I {skate} on Saturdays.", VERB), ("My {skate} is loose.", NOUN)),
        ),
        "general": "Not a verb here. Try a test: can you put *I* or *they* in front of it?",
        "sentences": (
            (
                "The goalie jumped and caught the puck.",
                (("jumped", "A doing verb."), ("caught", "A doing verb.")),
                (
                    ("goalie", "It is a noun, because “the goalie” fits."),
                    ("puck", "It is a noun, because “the puck” fits."),
                ),
            ),
            (
                "Dad whispered a secret to Mum.",
                (("whispered", "A saying verb."),),
                (
                    ("secret", "It is a noun, because “a secret” fits."),
                    ("Dad", "It is a name, so it is a noun."),
                    ("Mum", "It is a name, so it is a noun."),
                ),
            ),
            (
                "I think this puzzle is hard.",
                (
                    ("think", "A thinking verb."),
                    ("is", "A being verb, because “it is” fits and it changes to “was”."),
                ),
                (
                    ("puzzle", "It is a noun."),
                    ("hard", "It describes the puzzle, so it is an adjective."),
                ),
            ),
            (
                "My cat loves warm blankets.",
                (("loves", "A feeling verb."),),
                (
                    ("warm", "It describes the blankets, so it is an adjective."),
                    ("cat", "It is a noun."),
                    ("blankets", "It is a noun."),
                ),
            ),
            (
                "Our house has a blue door, and it seems old.",
                (("has", "A having verb."), ("seems", "A being verb.")),
                (
                    ("blue", "It is an adjective."),
                    ("old", "It is an adjective."),
                    ("house", "It is a noun."),
                    ("door", "It is a noun."),
                ),
            ),
        ),
    },
    ADJECTIVE: {
        "title": "Adjectives",
        "plural": "adjectives",
        "meaning": "An adjective is a describing word. It tells you more about a noun.",
        "kinds": (
            ("Colour", ("red", "brown", "golden")),
            ("Size and shape", ("tiny", "huge", "round")),
            ("How it feels, sounds, tastes, or smells", ("soft", "loud", "salty", "sweet")),
            ("Feelings", ("happy", "scared", "grumpy")),
            ("What you think of it", ("funny", "beautiful", "boring")),
            ("Comparing", ("tall", "taller", "tallest")),
        ),
        "tests": (
            ("Does it fit in *the ___ dog*?", "“the {fluffy} dog” works. “the {quickly} dog” ✗ sounds wrong."),
            ("Does it fit after *is* or *seems*?", "The soup is {hot}. The dog seems {happy}."),
            ("Can you put *very* in front, or add *-er* or *-est*?", "very {happy}, {taller}, {funniest}"),
            ("Watch out: {friendly} ends in -ly, but it is an adjective, because “the {friendly} dog” fits.", ""),
        ),
        "pairs": (
            (("It is a {fast} car.", ADJECTIVE), ("She runs {fast}.", ADVERB)),
            (("My bag is {light}.", ADJECTIVE), ("Turn on the {light}.", NOUN)),
        ),
        "general": "Not an adjective here. Try a test: does it fit in *the ___ dog*?",
        "sentences": (
            (
                "A tiny brown mouse ran under the old fridge.",
                (
                    ("tiny", "It tells the size."),
                    ("brown", "It tells the colour."),
                    ("old", "“The old dog” fits."),
                ),
                (
                    ("mouse", "It is a noun."),
                    ("fridge", "It is a noun."),
                    ("ran", "It is a verb."),
                ),
            ),
            (
                "The soup was hot and salty.",
                (
                    ("hot", "It fits after “is”: “The soup is hot.”"),
                    ("salty", "It fits after “is”: “The soup is salty.”"),
                ),
                (
                    ("soup", "It is a noun."),
                    ("was", "It is a being verb."),
                ),
            ),
            (
                "The happy kids built a huge snowman.",
                (("happy", "A feeling."), ("huge", "It tells the size.")),
                (
                    ("kids", "It is a noun."),
                    ("snowman", "It is a noun."),
                    ("built", "It is a verb."),
                ),
            ),
            (
                "That was the funniest joke ever.",
                (("funniest", "Comparing, because it ends in -est."),),
                (
                    ("joke", "It is a noun."),
                    ("was", "It is a verb."),
                    ("ever", "It is an adverb."),
                ),
            ),
            (
                "The friendly dog is taller than my sister.",
                (
                    ("friendly", "“The friendly dog” fits, even though it ends in -ly."),
                    ("taller", "Comparing, because it ends in -er."),
                ),
                (
                    ("dog", "It is a noun."),
                    ("sister", "It is a noun."),
                    ("is", "It is a being verb."),
                ),
            ),
        ),
    },
    ADVERB: {
        "title": "Adverbs",
        "plural": "adverbs",
        "meaning": "An adverb tells more about a verb: how, when, where, or how often something happens.",
        "kinds": (
            ("How", ("quickly", "slowly", "carefully", "well", "hard")),
            ("When", ("yesterday", "today", "soon", "early")),
            ("Where", ("here", "outside", "upstairs", "away")),
            ("How often", ("always", "often", "never", "sometimes")),
            (
                "How much, which can also tell more about an adjective or another adverb, as in “{very} cold”",
                ("very", "really", "too"),
            ),
        ),
        "tests": (
            ("Ask about the verb: *how? when? where? how often?*", "She skated {carefully}. How did she skate? {Carefully}."),
            ("Can you move it to another place in the sentence?", "{Yesterday} we went skating. We went skating {yesterday}."),
            (
                "A clue: many adverbs end in -ly, like {quickly}. But not all do ({fast}, {well}, {soon}), "
                "and not every -ly word is an adverb (the {friendly} dog).",
                "",
            ),
        ),
        "pairs": (
            (("We caught an {early} bus.", ADJECTIVE), ("We left {early}.", ADVERB)),
            (("We worked {hard}.", ADVERB), ("I sat on a {hard} rock.", ADJECTIVE)),
        ),
        "general": "Not an adverb here. Try a test: does it tell how, when, where, or how often?",
        "sentences": (
            (
                "The friendly lady waved happily.",
                (("happily", "It tells how she waved."),),
                (
                    ("friendly", "It ends in -ly, but “the friendly dog” fits, so it is an adjective."),
                    ("waved", "It is a verb."),
                ),
            ),
            (
                "Yesterday we skated outside.",
                (("Yesterday", "It tells when."), ("outside", "It tells where.")),
                (("skated", "It is a verb."),),
            ),
            (
                "Leo always eats his breakfast quickly.",
                (("always", "It tells how often."), ("quickly", "It tells how.")),
                (("eats", "It is a verb."), ("breakfast", "It is a noun.")),
            ),
            (
                "The fast runner finished early.",
                (("early", "It tells when she finished."),),
                (
                    ("fast", "It tells about the runner, a noun, so here it is an adjective."),
                    ("finished", "It is a verb."),
                ),
            ),
            (
                "Mia sings very well.",
                (
                    ("well", "It tells how she sings."),
                    ("very", "It tells how much, and it tells more about “well”."),
                ),
                (("sings", "It is a verb."), ("Mia", "It is a noun.")),
            ),
        ),
    },
}


def try_sentence(text: str, targets: Sequence[tuple[str, str]], traps: Sequence[tuple[str, str]]) -> dict:
    """Return a Try it sentence for the page: its pieces, and each word's kind and reason, or None for the general one."""
    words = split_words(text)
    marked: list[dict | None] = [None] * len(words)
    for kind, listed in (("target", targets), ("trap", traps)):
        for number, (entry, reason) in enumerate(listed, 1):
            for position in entry_positions(entry, number, words, f"{text!r} {kind}s"):
                if marked[position] is not None:
                    raise ValueError(f"{text!r}: {entry!r} is marked twice")
                marked[position] = {"kind": kind, "reason": markup(reason)}
    return {"pieces": segments(text), "words": marked}


def try_data(lessons: Sequence[str]) -> list[dict]:
    """Return what the page's Try it needs for each of ``lessons``."""
    return [
        {
            "part": part,
            "plural": LESSONS[part]["plural"],
            "general": markup(LESSONS[part]["general"]),
            "sentences": [try_sentence(*sentence) for sentence in LESSONS[part]["sentences"]],
        }
        for part in lessons
    ]


def _lesson_html(part: str) -> str:
    lesson = LESSONS[part]
    kinds = "\n".join(
        f'<li><span class="kind">{markup(label)}:</span> '
        + ", ".join(f'<span class="blue">{_e(word)}</span>' for word in words)
        + "</li>"
        for label, words in lesson["kinds"]
    )
    tests = "\n".join(
        f'<li><p class="test">{markup(question)}</p>' + (f'<p class="test-example">{markup(example)}</p>' if example else "") + "</li>"
        for question, example in lesson["tests"]
    )
    pairs = "\n".join(
        "<li>" + "<br>".join(f"{markup(sentence)} <span class=\"job\">({_e(job)})</span>" for sentence, job in pair) + "</li>"
        for pair in lesson["pairs"]
    )
    return (
        f'<section class="lesson" data-lesson="{part}">\n'
        f'<button type="button" class="lesson-button big" id="lesson-button-{part}" aria-expanded="false" '
        f'aria-controls="lesson-{part}">{_e(lesson["title"])}</button>\n'
        f'<div class="lesson-panel" id="lesson-{part}" inert><div class="lesson-inner">\n'
        f'<p class="meaning">{markup(lesson["meaning"])}</p>\n'
        f'<h2>Kinds of {_e(lesson["plural"])}</h2>\n<ul class="kinds">\n{kinds}\n</ul>\n'
        f"<h2>Tests</h2>\n<ul class=\"tests\">\n{tests}\n</ul>\n"
        f'<h2>Same word, different job</h2>\n<ul class="pairs">\n{pairs}\n</ul>\n'
        f'<h2>Try it</h2>\n<div class="try-it" data-lesson="{part}"></div>\n'
        "</div></div>\n</section>"
    )


def help_html(lessons: Sequence[str]) -> str:
    """Return the Help button, the question before help ends a sentence, and the help page, or "" with no lessons."""
    if not lessons:
        return ""
    body = "\n".join(_lesson_html(part) for part in lessons)
    return (
        '<button type="button" id="help-button" class="practice" hidden>Help</button>\n'
        '<div id="help-confirm" role="dialog" aria-label="Open help" hidden>\n'
        "<p id=\"help-confirm-text\">Opening help ends this sentence with 0 points. Your sorted words won't be checked.</p>\n"
        '<button type="button" id="help-open">Open help</button>\n'
        '<button type="button" id="help-stay">Keep going</button>\n'
        "</div>\n"
        '<div id="help" role="dialog" aria-label="Parts of speech help" hidden>\n'
        '<div id="help-body">\n<h1>Parts of speech help</h1>\n'
        f'<div id="lessons">\n{body}\n</div>\n</div>\n'
        '<div id="help-footer"><button type="button" id="help-back" class="big">Back to the quiz</button></div>\n'
        "</div>\n"
    )


HELP_STYLE = """\
header { position: relative; z-index: 7; }
#confirm { z-index: 8; }
#help { position: fixed; top: 3.2rem; left: 0; right: 0; bottom: 0; z-index: 5; background: var(--page-bg); display: flex;
  flex-direction: column; text-align: left; }
#help-body { flex: 1; overflow-y: auto; padding: 1rem 1.5rem 2rem; }
#help-body > * { max-width: 60rem; margin-left: auto; margin-right: auto; }
#help-body h1 { font-size: 2.4rem; margin: 0 auto 1.2rem; }
#help-footer { padding: 0.6rem; text-align: center; border-top: 1px solid var(--control-border); }
#help-confirm { position: fixed; right: 1rem; bottom: 5.6rem; z-index: 6; max-width: 24rem; background: var(--surface);
  border: 1px solid var(--control-border); border-radius: 6px; padding: 0.8rem 1rem; box-shadow: 0 2px 8px var(--shadow); text-align: left; }
#help-confirm p { font-size: 1.2rem; margin: 0; }
#help-confirm button { margin: 0.6rem 0.3rem 0 0; font-size: 1.1rem; }
.lesson { margin: 0 auto 1rem; }
.lesson-button { display: block; width: 100%; text-align: left; font-size: 2.2rem; }
.lesson-button[aria-expanded="true"] { background: var(--accent-hover); }
.lesson-panel { display: grid; grid-template-rows: 0fr; transition: grid-template-rows var(--expand-duration) var(--expand-easing); }
.lesson-panel.open { grid-template-rows: 1fr; }
.lesson-inner { min-height: 0; overflow: hidden; padding: 0 0.4rem; font-size: 1.6rem; line-height: 1.45; color: var(--strong-text); }
.lesson-inner .meaning { margin: 1rem 0; font-size: 1.8rem; }
.lesson-inner h2 { font-size: 1.9rem; margin: 1.4rem 0 0.5rem; }
.lesson-inner ul { margin: 0; padding-left: 1.6rem; }
.lesson-inner li { margin-bottom: 0.5rem; }
.lesson-inner p { margin: 0; }
.lesson-inner .test-example { margin-top: 0.15rem; }
.lesson-inner .kind { font-weight: bold; }
.lesson-inner .job { color: var(--muted); }
#help .blue { color: var(--entry); }
.try-it { padding-bottom: 1rem; }
.try-it .try-ask { font-size: 2rem; font-weight: bold; }
.try-it .try-count { color: var(--muted); }
.try-it .try-sentence { font-size: 2.5rem; line-height: 1.6; margin: 0.6rem 0; user-select: none; -webkit-user-select: none; }
.try-word { border-radius: 6px; padding: 0 0.08em; cursor: pointer; border: 3px solid transparent; }
.try-word:hover { background: var(--highlight); }
.try-word.green { color: var(--right); background: var(--right-soft); }
.try-word.red { color: var(--mark); background: var(--wrong-soft); }
.try-word.missed { border-color: var(--right); }
.try-word.marked, .try-it.stopped .try-word { cursor: default; }
.try-it.stopped .try-word:not(.marked):hover { background: none; }
.try-reasons { list-style: none; padding-left: 0 !important; }
.try-reasons .good { color: var(--right); }
.try-reasons .bad { color: var(--mark); }
.try-reasons .word { font-weight: bold; }
.try-done { font-size: 1.9rem; font-weight: bold; color: var(--right); min-height: 0; margin: 0.6rem 0 !important; }
.try-it button { font-size: 1.5rem; padding: 0.4em 1.2em; margin: 0.4rem 0.4rem 0 0; }
"""

# Run inside the page's function before its own script, so its functions may be used there.
# Its top level only finds elements and adds listeners; its functions read the page's state when called.
HELP_SCRIPT = """\
  const helping = Array.isArray(config.lessons) && config.lessons.length > 0;
  const helpButton = $("help-button"), helpBox = $("help"), helpBack = $("help-back"), helpBody = $("help-body");
  const helpAsk = $("help-confirm"), helpAskText = $("help-confirm-text"), helpOpen = $("help-open"), helpStay = $("help-stay");
  const LESSON_PARTS = ["noun", "verb", "adjective", "adverb"];
  let helpFrom = null;
  let helpEnded = null;

  function lessonPart(name) {
    let folded = String(name).trim().toLowerCase();
    if (folded.endsWith("s")) folded = folded.slice(0, -1);
    return LESSON_PARTS.includes(folded) ? folded : null;
  }

  function lessonOrder(rows) {
    const first = [];
    for (const name of rows || []) {
      const part = lessonPart(name);
      if (part && !first.includes(part)) first.push(part);
    }
    return [...first, ...LESSON_PARTS.filter((part) => !first.includes(part))];
  }

  function helpShown() {
    return helping && !helpBox.hidden;
  }

  function helpAsking() {
    return helping && !helpAsk.hidden;
  }

  function helpSync() {
    if (!helping) return;
    const screen = phase === "start" || phase === "asking" || phase === "reveal" || phase === "waiting";
    helpButton.hidden = !screen || helpShown();
    if (phase !== "asking") helpAsk.hidden = true;
  }

  function askHelp() {
    helpAskText.textContent = (current && current.help_ends ? "Opening help ends this quiz." : "Opening help ends this sentence with 0 points.")
      + " Your sorted words won't be checked.";
    helpAsk.hidden = false;
    refresh();
    helpStay.focus();
  }

  function keepGoing() {
    if (!helpAsking()) return;
    helpAsk.hidden = true;
    refresh();
    helpStay.blur();
  }

  async function closeForHelp() {
    if (phase !== "asking" || !helpAsking()) return;
    helpAsk.hidden = true;
    sorter.cancel();
    sorter.arrive();
    phase = "waiting";
    timing = false;
    clearTimeout(expiry);
    render();
    const result = await post("help", { id: current.id });
    if (!result) return;
    counts(result);
    timer.hidden = true;
    openHelp("closed", current.parts, result);
  }

  function openHelp(from, rows, ended) {
    helpFrom = from;
    helpEnded = ended || null;
    const box = $("lessons");
    for (const part of lessonOrder(rows)) {
      const section = box.querySelector('.lesson[data-lesson="' + part + '"]');
      if (section) box.appendChild(section);
      if (section) showLesson(section, false);
    }
    if (from === "reveal") clearTimeout(waitTimer);
    for (const section of document.querySelectorAll("main > section")) section.inert = true;
    const header = document.querySelector ? document.querySelector("header") : null;
    if (header && header.getBoundingClientRect) helpBox.style.top = Math.max(0, header.getBoundingClientRect().bottom) + "px";
    helpBox.hidden = false;
    helpBody.scrollTop = 0;
    refresh();
    helpBack.focus();
  }

  function closeHelp() {
    if (!helpShown()) return;
    helpBox.hidden = true;
    for (const section of document.querySelectorAll("main > section")) section.inert = false;
    const from = helpFrom, ended = helpEnded;
    helpFrom = null;
    helpEnded = null;
    if (from === "closed") {
      if (ended && ended.finished) end(ended);
      else ask();
      return;
    }
    if (from === "reveal") waitTimer = setTimeout(onward, config.nextWaitMs);
    refresh();
    helpBack.blur();
    if (from === "start") startButton.focus();
    else if (from === "reveal" && !nextButton.disabled) nextButton.focus();
  }

  function showLesson(section, open) {
    const button = section.querySelector(".lesson-button"), panel = section.querySelector(".lesson-panel");
    button.setAttribute("aria-expanded", open ? "true" : "false");
    panel.classList.toggle("open", open);
    panel.inert = !open;
    if (open) tryIt(section.querySelector(".try-it"));
  }

  function chooseLesson(section) {
    const opening = section.querySelector(".lesson-button").getAttribute("aria-expanded") !== "true";
    for (const other of $("lessons").querySelectorAll(".lesson")) {
      const open = other.querySelector(".lesson-button").getAttribute("aria-expanded") === "true";
      if (other === section) showLesson(other, opening);
      else if (open) showLesson(other, false);
    }
  }

  function tryText(found, part, plural) {
    return found === 1 ? "You found the 1 " + part + "!" : "You found all " + found + " " + plural + "!";
  }

  function tryIt(box) {
    const lesson = config.lessons.find((each) => each.part === box.dataset.lesson);
    let at = 0, found = 0, total = 0, clicked = [], stopped = false, spans = [];
    box.innerHTML = '<p class="try-ask"></p><p class="try-count"></p><p class="try-sentence"></p>'
      + '<ul class="try-reasons"></ul><p class="try-done" aria-live="polite"></p>'
      + '<button type="button" class="try-show">Show me</button>'
      + '<button type="button" class="try-next" hidden>Next sentence</button>'
      + '<button type="button" class="try-again" hidden>Try again</button>';
    const prompt = box.querySelector(".try-ask"), count = box.querySelector(".try-count"), line = box.querySelector(".try-sentence");
    const reasons = box.querySelector(".try-reasons"), done = box.querySelector(".try-done");
    const showMe = box.querySelector(".try-show"), next = box.querySelector(".try-next"), again = box.querySelector(".try-again");
    prompt.textContent = "Click all the " + lesson.plural;

    function targets() {
      return lesson.sentences[at].words.filter((word) => word && word.kind === "target").length;
    }

    function reason(id, good, missed) {
      const word = lesson.sentences[at].words[id];
      const item = document.createElement("li");
      item.className = good ? "good" : "bad";
      const name = document.createElement("span");
      name.className = "word";
      name.textContent = (good ? "\\u2713 " : "\\u2717 ") + spans[id].textContent + (missed ? " (missed)" : "") + ": ";
      const text = document.createElement("span");
      text.innerHTML = word ? word.reason : lesson.general;
      item.appendChild(name);
      item.appendChild(text);
      reasons.appendChild(item);
    }

    function finishSentence() {
      stopped = true;
      box.classList.add("stopped");
      showMe.hidden = true;
      const last = at === lesson.sentences.length - 1;
      next.hidden = last;
      again.hidden = !last;
      if (last) {
        done.textContent = (done.textContent ? done.textContent + " " : "") + "You found " + found + " of " + total + " " + lesson.plural + ".";
        again.focus();
      } else {
        next.focus();
      }
    }

    function show() {
      const sentence = lesson.sentences[at];
      count.textContent = "Sentence " + (at + 1) + " of " + lesson.sentences.length;
      line.textContent = "";
      reasons.textContent = "";
      done.textContent = "";
      spans = [];
      clicked = [];
      stopped = false;
      box.classList.remove("stopped");
      for (const piece of sentence.pieces) {
        if (piece.word === undefined) {
          line.appendChild(document.createTextNode(piece.text));
          continue;
        }
        const span = document.createElement("span");
        span.className = "try-word";
        span.dataset.word = String(piece.word);
        span.textContent = piece.text;
        spans[piece.word] = span;
        line.appendChild(span);
      }
      total += targets();
      showMe.hidden = false;
      next.hidden = true;
      again.hidden = true;
    }

    line.addEventListener("click", (event) => {
      const span = event.target.closest(".try-word");
      if (!span || stopped) return;
      const id = Number(span.dataset.word);
      if (clicked.includes(id)) return;
      clicked.push(id);
      const word = lesson.sentences[at].words[id];
      const good = Boolean(word && word.kind === "target");
      span.classList.add("marked", good ? "green" : "red");
      reason(id, good, false);
      if (!good) return;
      found += 1;
      const hit = clicked.filter((each) => {
        const marked = lesson.sentences[at].words[each];
        return marked && marked.kind === "target";
      }).length;
      if (hit === targets()) {
        done.textContent = tryText(hit, lesson.part, lesson.plural);
        finishSentence();
      }
    });
    showMe.addEventListener("click", () => {
      if (stopped) return;
      lesson.sentences[at].words.forEach((word, id) => {
        if (!word || word.kind !== "target" || clicked.includes(id)) return;
        spans[id].classList.add("missed");
        reason(id, true, true);
      });
      finishSentence();
    });
    next.addEventListener("click", () => {
      if (at >= lesson.sentences.length - 1) return;
      at += 1;
      show();
    });
    again.addEventListener("click", () => {
      at = 0;
      found = 0;
      total = 0;
      show();
    });
    show();
  }

  if (helping) {
    helpButton.addEventListener("click", () => {
      if (phase === "start" || phase === "reveal") openHelp(phase, phase === "reveal" && current ? current.parts : []);
      else if (phase === "asking" && !helpAsking()) askHelp();
    });
    helpStay.addEventListener("click", keepGoing);
    helpOpen.addEventListener("click", closeForHelp);
    helpBack.addEventListener("click", closeHelp);
    for (const button of [helpButton, helpOpen, helpStay]) button.addEventListener("mousedown", (event) => event.preventDefault());
    $("lessons").addEventListener("click", (event) => {
      const button = event.target.closest(".lesson-button");
      if (button) chooseLesson(button.closest(".lesson"));
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      if (helpAsking()) keepGoing();
      else if (helpShown() && confirmBox.hidden) closeHelp();
    });
  }
"""
