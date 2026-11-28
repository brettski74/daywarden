# Daywarden

Daywarden manages a household's internet time and the tasks children do to earn it.

## Language

### Deployment

**Environment**:
A named machine, and the user on it, that daywarden is deployed to, such as `uat` or `prod`.
_Avoid_: Target, server

### Quizzes

**Abandonment**:
The end of a whole attempt when the child gives it up.
_Avoid_: Abandoned sentence, abandoned question

**Timeout**:
The outcome of one sentence or question that closed before it was answered correctly in its tries, because its time ran out or the attempt was given up.

**Closed for help**:
The outcome of one sentence ended with no points because the child opened **Help** while it was open.
_Avoid_: Forfeit, abandoned, skipped

**Help**:
The page of guidance a child can open from a quiz. In a parts of speech quiz it holds **Lessons**.
_Avoid_: Tutorial

**Lesson**:
One part of speech's explanation in **Help**: what it is, the kinds of word it covers, the tests for spotting it, and its **Try it**.

**Try it**:
The short sentences at the end of a **Lesson** where the child marks every word of that part of speech and is told straight away why each is right or wrong.
