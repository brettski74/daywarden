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

### Sentence types

**Sentence type**:
What a sentence does: a declarative sentence tells, an interrogative sentence asks, an exclamatory sentence shows strong feeling, and an imperative sentence gives a command or makes a request.
_Avoid_: Sentence kind, sentence classification

**Sentence type pool**:
A named set of sentences, each with its **Sentence type** and end mark, that sentence type tasks draw from.
_Avoid_: Sentence pool, which is a parts of speech pool

### Maths

**Answer form**:
What a maths question tells the child to give: an exact answer, a fraction in simplest form, a decimal to a number of places, or exponent form. An answer with the right value in another form uses a try but does not end the question.

**Simplest form**:
An exact answer with fractions in lowest terms, no root in a denominator, roots simplified (2√3, not √12), and whole numbers written as whole numbers. A terminating decimal counts unless the answer form asks for a fraction, and exponent form asks for a single power or product of powers (2⁷, not 128).
_Avoid_: Reduced form, canonical form

**Pattern**:
One shape of generated maths question with a fixed method of solution, such as brackets on both sides, filled with new numbers each time it is asked.
_Avoid_: Template, question type

**Worked solution**:
The steps of a maths question's method, in order, shown to the child after he misses it and kept on the attempt page.
_Avoid_: Working, answer key

**Word problem**:
A problem told in words, which the child answers by defining variables, writing a system of equations, and giving the asked quantities.

**Formula problem**:
A problem built on given formulas, which the child answers by isolating one letter and giving its value to a stated number of places.

**Quantity**:
A named amount in a **Word problem**, such as "Zoe's coins", that a child's variable can stand for. Every quantity has a value the problem determines.

**Distractor**:
A **Quantity** the problem determines but does not need or ask for, offered so the choice of quantities does not give the method away.

**Interval notation**:
An inequality's answer written as its two end points between brackets, such as [−1, ∞) or (26/5, 18]. A square bracket includes the end point, a round one does not, and ∞ always takes a round one.
