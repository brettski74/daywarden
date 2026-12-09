# Hierarchical policy

Status: agreed on 2026-10-26 and built by [S008](../stories/done/S008-hierarchical-policy.md).

This note describes the household policy model.

# Model

Rules are the structure. Site groups, client groups, time windows, and quotas are named values a rule can test. Nesting has no required order. The engine walks the list it was given.

Before any rule runs, the request is classified once.

- **Site group.** The configured site groups are tried in priority order, lowest number first. The first group whose pattern matches is the request's site group. A group named `default` is not written in the file. It is the group that remains after every configured group has failed to match. It has no priority and no patterns. It is never consulted while configured groups are still being tried, so a low priority number on some other group cannot hide the groups that follow it.
- **Client group.** The address is looked up in the configured client groups. It belongs to at most one of them. An address in none of them belongs to the implicit client group `default`. That group is not written in the file. It has no address list.

`default` is a reserved name in both of those namespaces. Defining a site group or a client group with that name is a load error. In a `site_group` condition it means the implicit site group. In a `client_group` condition it means the implicit client group. Other namespaces may still use the spelling.

A request always has both attributes. Rules test those attributes. They do not run the pattern match or the address match again. A rule set that never mentions client group still runs for every address, and the address is still recorded against whichever client group it fell into, including `default`.

Usage is recorded against that same pair. A site does not match one group in the rules and a different group in the log. Counting the same traffic against several limits is a quota's job, and it is explicit.

## Namespaces

Site groups, client groups, time windows, quotas, rule sets, and tasks are six namespaces. A name is unique inside its own namespace. The same spelling may be used in two namespaces. A field that expects a site group accepts only a site group. The same rule applies to client groups, time windows, quotas, rule sets, and tasks.

References are resolved after every included file has been read. A name that resolves to nothing is a load error. A second definition of the same name in the same namespace is a load error. A later file does not extend or replace an earlier definition.

## Site groups

A configured site group has a name, a unique integer priority, and a list of glob patterns. The name `default` is reserved for the implicit remainder and cannot be used here. Pattern matching stays as it is:

- A pattern containing `://` is matched against the absolute URL with the fragment removed.
- Any other pattern is matched against the host only.
- Matching ignores case. `*` matches any run of characters, including `/`. `?` matches one character.
- `*.youtube.com` matches `www.youtube.com` and does not match `youtube.com`.

Overlapping patterns are expected. A narrower group is given a lower priority number than the wider group it sits inside, and the first match wins. The implicit `default` group is what remains. It is not a configured group whose patterns were ignored, and it is not placed in the priority list.

A `site_group` condition is true when the request's classified site group is one of the groups the rule names. That includes `default`.

## Client groups

A client group is a named set of addresses. It has no priority. An address is an IP or a DNS name. DNS names are resolved when the policy is loaded. If a name does not resolve, the group keeps the addresses stored by the last load that did resolve it. Resolved addresses are compared in their canonical form, so an IPv4 address and the IPv4-mapped IPv6 form of the same address are the same address.

The group is not a user account. Which person sits at the machine is out of scope. There is no separate sign-in for the child. Quotas, revision counts, and task assignments hang off the client group the address belongs to.

An address listed twice is a load error. That includes two entries in one group, the same address in two groups, and two DNS names that resolve to one address. Client groups are explicit lists of machines on this network. Overlap is not a narrowing the way a glob can be, and the load fails rather than picking a winner.

The implicit `default` client group holds every address that belongs to no configured group. Every such address shares that one group: one revision count, one set of task assignments, and one balance on each quota. An unknown computer is refused when no rule grants access to `default`. That is the ordinary fall-through under rules. It does not need a final deny written out. A policy can also name `default` and handle it on purpose.

The household has one IANA timezone. It defines "now" and "today" for every group. Leave it unset to use the timezone of the machine running the service.

## Time windows

A time window has a name and one or more periods, written in that one definition. Using the name again is a load error.

Each period has a start, an end, and an optional day constraint. The window is true when the household-local time falls inside any period.

The end is the next moment after the start at which the clock shows the end time, plus any extra days. The start is included and the end is excluded. There is no way to place the end before the start, and there is no empty period.

- An end clock later than the start falls on the same day. At 15:00, a period ending at 15:00 is a different case, below. A period of `15:00–19:00` contains 15:00 and does not contain 19:00.
- An end clock earlier than the start falls on the next day. Saturday `22:00–07:00` contains Saturday 23:30 and Sunday 06:30, and does not contain Saturday 06:30. The named day is the day the period starts.
- An end clock equal to the start falls 24 hours later. Friday `14:00–14:00` is Friday 14:00 through Saturday 14:00, not including Saturday 14:00. It is not an empty period.

An end may add whole days with a `+n` suffix, where `n` is a whole number of zero or more. Omitted, it means `+0`. A negative `n` is a load error. The suffix adds `n` times 24 hours after the moment above. Friday `14:00` through Sunday `14:00` is start `14:00`, end `14:00+1`, day Friday: the base end is Saturday 14:00, and one extra day moves it to Sunday 14:00. Friday 14:00 through Sunday 18:00 is end `18:00+2`. The `+0` end would be Friday 18:00, and two extra days move it to Sunday 18:00.

The period starts only on a day the day constraint names. Saturday 10:00 is inside the Friday `18:00+2` period because it sits between Friday 14:00 and Sunday 18:00. It is not a second start. A period with no day constraint can start on any day. An empty day list is rejected. A multi-day period with no day constraint starts every day, so the spans overlap and the window is true more often than a Friday-only span. The day constraint belongs on a multi-day period.

Day names may be written as a range. `monday-thursday` is Monday, Tuesday, Wednesday, and Thursday. `friday-tuesday` is Friday, Saturday, Sunday, Monday, and Tuesday. The range walks forward through the week and wraps. A range whose two ends are the same day, such as `friday-friday`, is a load error. Write `friday`.

`day` and `days` are the same constraint. `days` is the form the model stores. `day` is the convenience for a single weekday name, and it does not accept a range. Specifying both is a load error. Neither means every day.

Clock values are `HH:MM` or `HHMM`, written as quoted strings. The loader rejects anything else.

An unquoted `0700` is not a clock. In YAML 1.1 a leading zero marks octal, and a full parser produces the integer 448. PyYAML's `safe_load` does that. Unquoted `14:00` is sexagesimal, 14×60, and the same loader produces 840. Unquoted `7:00` produces 420. Unquoted `07:00` and `00:00` happened to stay strings in that loader, because the sexagesimal rule requires the hour to start with 1–9. That accident is not something to rely on. An integer that arrived from an unquoted clock is a load error, not a time.

## Quotas

A quota has a name, a rule set that decides whether traffic accrues, a grace for each side, and optional limits. Time is a duration such as `2h`, `120m`, or `7200s`. A bare number is rejected, so a bucket count cannot sneak in. Bytes use a case-sensitive suffix:

| Written | Bytes |
| --- | --- |
| `720b` | 720 |
| `720k` | 720 × 1,024 |
| `720M` | 720 × 1,024 × 1,024 |
| `720G` | 720 × 1,024³ |
| `720T` | 720 × 1,024⁴ |

`m` on a duration is minutes. `M` on a size is megabytes. `720MB`, `720KB`, and a bare number are rejected.

A quota does not have to set either limit. It can exist only as an accrual point for traffic its rule set accepts. A missing time limit is a time limit of zero. A missing byte limit is a byte limit of zero. `time_remaining` is true only when ended time is strictly under the time limit. `volume_remaining` is true only when stored bytes are strictly under the byte limit. Against a limit of zero both are false, including when nothing has accrued yet. A rule that checks the missing side always takes its false branch.

Rejecting that at load time, when a rule checks a side whose limit is zero, is worth doing but is not required. The runtime result is already a failed check.

The balance is stored per client group, including the implicit `default` group. Two client groups that reference one quota each have their own remaining time and bytes. A single shared pool is out of scope. The rule set on the quota is the place a pool can be introduced later, without putting one in now.

Balances reset at household-local midnight. Unused time and unused bytes do not carry into the next day. Other reset periods are out of scope.

### What accrues

Accrual is decided by the quota's rule set, evaluated on its own when an observation arrives.

The rule set returns a decision. For accrual that decision is read before the access path turns a top-level continue into a deny:

| Decision of the quota's rule set | Accrues to this client group's balance |
| --- | --- |
| `allow` | yes |
| `continue` | yes |
| `deny` | no |
| `redirect` | no |

`allow` and `continue` both accrue because a rule set can be used in two places. In the access path, `allow` authorizes and `continue` means the question is still open. On the quota, both mean "this traffic belongs here." A set that only classifies should continue when it matches and deny when it does not. A set that also authorizes may allow. If that same set is evaluated from the access rules, the allow authorizes the request as well as classifying it. That double duty is available on purpose. A classify-only set should not allow, or a caller that evaluates it will open the site.

Falling off the end of the quota's rule set is a continue, so it accrues. With omitted actions defaulting to continue, this is the sharp edge: a rule that names the entertainment sites and does not deny the false branch accrues school traffic too. The false branch continued, continue accrues, and there is no later rule inside that set to deny. A quota rule set that means "these sites and no others" denies the false branch, or ends in an explicit deny.

```yaml
entertainment_meter:
  - condition: site_group
    group: entertainment
    when_true: { action: continue }
    when_false: { action: deny, message: "Not entertainment." }
```

Several quotas may accrue the same observation. Each quota's rule set is evaluated separately. That is the explicit way to count one transfer toward two limits. Overlapping site patterns do not do it, because classification has already picked one site group.

Every observation has a client group and a site group, each of which may be the implicit `default`. Accrual uses that client group's balance. A quota rule set that continues for `default` records the traffic there. It does not disappear.

Denied and redirected access decisions produce no observation. The addon arms metering only for a flow it is forwarding. The proxy's own `403` or `302` is not upstream traffic and is not reported. A redirect causes the browser to make a new request. That request is classified and decided on its own. If it is forwarded, that later observation is what can accrue, and it accrues according to the quota rule sets and the new URL. The revision-task host accrues to a quota only when that quota's rule set says so for the task URL.

The measuring rules already built stay in force for whatever the rule set accepts:

- The day is cut into buckets of `bucket_length`. The default is five minutes. The length divides a 24-hour day and is aligned to local midnight. The length is household-wide.
- Time accrued is the sum of ended buckets. An open bucket does not add its length yet. A bucket keeps the length it was opened with. Changing the bucket length does not resize a quota or rewrite ended buckets.
- Bytes accrued include a bucket that has not ended. The proxy meters the request body, sent up, and the response body, sent down, apart. Each observation carries `bytes_up` and `bytes_down`, and `bytes`, their total, is what accrues. A report from an older proxy with only `bytes` is filed as downloaded.
- Yesterday's usage is not counted today. Another client group's usage is not counted.
- School and any other traffic that no quota accepts is still stored against its client group and site group. The usage graph does not depend on a quota existing.
- `time_remaining` and `volume_remaining` use the limits above. Grace is not added to either test. A new transfer is refused once the limit is reached, while the balance is still inside the grace. A zero limit refuses the new transfer immediately.

These do not break the finished accounting behaviour. The change is what an observation is filed under. It is filed once under the classified client group and site group, and again under each quota whose rule set returns allow or continue. Bucket length, ended buckets for time, open buckets for bytes, local midnight, and per-identity balances all stay.

### Grace

Each quota has a time grace and a volume grace. A new transfer is judged against the limit. Grace is not part of `time_remaining` or `volume_remaining`.

Built-in defaults are five minutes and `1M`. `1M` is 1,048,576 bytes. A household that wants different defaults sets `time_grace` and `volume_grace` once in the configuration. A quota may set either grace itself. The quota's value wins. An explicit zero is allowed and means the in-progress cut sits on the limit. A negative grace is a load error.

An allow records the flow. The record keeps the client group, the site group, and the URL from that approval, plus the earliest time a clock assumption on the walk runs out, plus a volume ceiling for each `volume_remaining` check whose true branch was taken. The decision document stays allow, deny, or redirect. The proxy sends the flow id. It does not learn the quotas or the windows.

These clock assumptions are the ones the walk actually evaluated:

- A `time_window`, whether it was true or false. A true window lasts until the period covering the request ends. A false window lasts until its next start. The household `time_grace` is added to that moment. The earlier of several windows is the one that is kept.
- A `tasks_required` check that was true. It lasts until the next local midnight, plus the household `time_grace`. A check that was false does not, because the count only goes up until the day resets.
- A `time_remaining` check that was true. It lasts until the bucket end at which ended time reaches that quota's limit plus that quota's own `time_grace`. The open bucket counts its full length at its end. That is the soonest a busy stream can exhaust the grace. A quiet gap makes the real moment later, and the next look moves the time forward. A check that was false does not schedule a quota deadline.

The stored time is the earliest of those. A `volume_remaining` check that was true stores the quota and the byte balance at its limit plus its volume grace. Bytes are not turned into a time, because they depend on how fast the transfer runs. The ceiling is the client group's balance, shared with its other transfers. A check whose true branch was not taken is not recorded. A quota the transfer accrues to, and that the access path did not require, does not cut it. A limit of zero never makes `time_remaining` or `volume_remaining` true, so that side is not a deadline and not a ceiling.

The access rules run when the request starts. They run again only when an observation finds the clock at the stored time, or a stored ceiling already reached. The re-walk uses the client group and the site group from the approval, and the policy loaded at that moment. The URL stays on the record. Allow replaces the time and the ceilings, and the transfer continues. Deny or redirect cuts. A redirect cannot be applied to a body that is already streaming, so it is a cut. A missing record is not a cut: a bypass and a report with no flow id both leave the transfer running.

The addon posts observations while bytes move, about once a minute and again when the flow ends. The observation response carries the cut. The service answers `{"action":"cut"}` on HTTP 200. The addon stops that transfer. The report sent as the flow ends can still say cut, and the addon does not tear down a transfer that has already finished. A timeout, a connection error, an empty body, or any response that is not that instruction leaves the transfer running. Failure is not a cut. A failed observation never changes a decision already taken. The decision path fails closed, and metering fails open.

A policy edit does not disturb a transfer until that stored time or a volume ceiling is reached. A change to who is in a client group, or which hosts are in a site group, is not applied to the transfer even then. Forcing every live transfer to classify and walk again on its next observation is left for later. A new request is still refused at the limit, without waiting for the grace, when a rule checks that side. During the grace, a new request already follows the flipped rule.

## Tasks

Under `tasks:`, each key is a task type, `arithmetic`, `capitalisation`, `equations`, `sentence_types`, `skip_counting`, `parts_of_speech`, `spelling`, or `parent_check`, and under each type each key is a task name. Each task has the common attributes below and a `body` with the settings its type needs. Each type's subsection after this one describes its body.

```yaml
tasks:
  arithmetic:
    week-1:
      group: younger
      body: { operation: addition, max_timeout: 10s, min_timeout: 4s, correct_answers_required: 10, operands: [{ from: 1, to: 9 }] }
  spelling:
    week-1:
      group: younger
    week-2:
      group: younger
```

A task is its type and its name together, written `<type>/<name>` in messages, such as `spelling/week-1`. Two tasks may share a name when their types differ, so `arithmetic/week-1` and `spelling/week-1` above are two tasks, each with its own address, history, dates, and limits. The same type and name twice is a load error, whether as a duplicate key in one file or in two files, and the error names both places. An included file may add tasks under a type that another file also uses. Every load error about a task names it as `<type>/<name>`, such as `task 'arithmetic/sums': body.operands entry 2: ...`. A file in the layout before S012, with `type:` inside each task, fails to load like any other malformed file.

The same type may appear on more than one task. `parts-of-speech-1` and `parts-of-speech-2` keep separate sentences, dates, and attempt history. Attempts are rows, not part of this file. Each attempt is stored with its task's type and name, and a task's history is the attempts with the same client group, type, and name. Editing a task, or removing it and putting it back, does not delete them, and a task with a new type under an old name starts with no history. S003.1 is the catalogue. S009 moves the household day off local midnight. Until then the day starts at midnight.

### Editing a task from the parent portal

Each task has a page in the parent portal, at `/parent/tasks/<type>/<name>`. Task Administration lists the tasks by name, adding the type in brackets where two tasks share a name. Saving it rewrites that task in whichever file defines it, including a file brought in by `include`. Only the fields that changed are rewritten. The file's comments, its layout, and every other entry stay exactly as they were, and a cleared field is removed from the file. A list of numbers that changed, such as a skip counting task's `difference` or an arithmetic task's `first` and `operands`, is written again whole, one flow mapping per entry, such as `- { from: 3, to: 9, weight: 10 }` for a difference and `- { from: 3, to: 9 }` for arithmetic, which has no weights, and loses any comments inside it. So the `decisions` service mounts the config directory writable. The other services still mount it read-only. Each file it writes keeps its owner and mode.

Before anything is written, the whole policy is checked with the changed file and with any spelling words already in their new pools, exactly as `dw check` would. A save that would not load is refused, and nothing changes. A good save is applied to every service as `dw reload` applies it, and committed to the config history as the signed-in parent, such as `2026-11-08 21:15 -0500 brett: saved task spelling/spelling`. A save first commits any hand edits it finds in the config directory, as `<time> hand edits found before a portal save`, when they pass the check, and refuses to save when they do not. A file changed on the server since the page was opened is not saved over: the page has to be reloaded first.

A spelling task's page chooses its four directory fields, `current_dir`, `revision_dir`, `attic_dir`, and `alphabet_dir`, from pull-downs that list every directory under `spelling/` in the data directory, at any depth, leaving out hidden ones. A save writes a changed field as its path from the data directory, such as `revision_dir: spelling/year-3/revision`, and removes a field set back to its default. Two fields on one directory are refused. New directory…, at the end of each pull-down, makes a directory under `spelling/` at once, with any missing parents, owned by the host user. It is not part of the save and makes no commit. A name is one or more parts separated by `/`, each of letters, digits, spaces, `-`, `_`, and `.`, not starting with `.` or a space, not ending with a space, and at most 255 bytes, and nothing may already be at that path, compared without regard to case. A save that points the task at new directories is checked like any other, so two new, empty pools are refused. The page then lists the words in the chosen directories, and the Words menu fills them.

A spelling task's words are set up at `/parent/tasks/spelling/<name>/words/<mode>`, opened from the Words menu on its page, and applied the same way. Replace Current, `replace-current`, is a new week: Apply moves the current words that are not on the list to revision. Add to Current, `add-current`, and Add to Revision, `add-revision`, move no word that is not listed. In every mode Apply is checked first with every word already in its new pool and every kept clip already in place. It moves each listed word into the mode's pool, writes each kept clip there in place of the word's older clip of that kind, and gives an existing plain word, such as `read`, the next free number when the list adds a new numbered meaning of it, such as `read.1`. Every step is a rename, and an older clip is moved aside into the setup until Apply has gone through, so a failure partway moves everything back and keeps the setup. A task has one setup in progress at a time. A setup started while the task's page shows unsaved directories works against those directories, and Apply writes them to the policy file with the words. A new spelling task on Create New Task has the Words menu once its name and type are locked in, because a task pointed at new, empty directories cannot be written until its pools have words. Its setup's Apply only moves the words into the setup's directories and writes no policy file, then goes back to Create New Task with the name, type, and directories filled in again, so a second setup can fill the other pool before Save writes the task. A change to the directories, `current_required`, or `revision_required` made with Apply is written, applied, and committed as a save is. The old `/week` address opens Replace Current.

A maths task's page (S050.6) lists the type's patterns or rules, each with an example question the server draws, a checkbox, and a weight. Saving writes `patterns` or `rules` as one flow mapping per entry (`- { pattern: brackets, weight: 3 }`), and `solutions` or `bases` as a name list. A list or choice the page leaves as the file has it, or as the type defaults it when the file leaves it out, leaves the file as it was, and a choice set to its default removes the field. A word problems task's page has its `pools` and settings, as a capitalisation task's has.

### Creating and renaming a task from the parent portal

Create New Task, at the top of Task Administration, opens `/parent/new-task`. The parent types a name and chooses one of the types `arithmetic`, `capitalisation`, `equations`, `exponents`, `inequalities`, `parts_of_speech`, `skip_counting`, `spelling`, or `word_problems`. A `parent_check` task is not made there. The first Save locks in the name and type and writes nothing. Then the type's own fields open, starting from an empty body, and the next Save writes the task. It is checked, applied, and committed as any save is, as `<time> <parent>: created task <type>/<name>`. The new task goes in a file of its own in `tasks.d` beside the root policy file. When there is no `tasks.d`, the save makes it. When the root policy file does not include `tasks.d`, the save adds it to the root file's `include` list, or adds an `include` list holding it, and the rest of that file stays as it was. Both files are in the one commit. The new file holds only `tasks:` and the one task, with empty fields left out.

A task's page has Rename beside Save. A rename changes only the task's key in its file, keeping the file's comments and layout, and is committed as `<time> <parent>: renamed task <type>/<old> to <type>/<new>`. When the task is the only one in a file in `tasks.d`, the file is renamed to the new name's file name as well, in the same commit, so `git log --follow` on the new file shows its earlier versions. A task in the root policy file, in a file outside `tasks.d`, or sharing a file with another task keeps its file. The task's stored attempts move to the new name, so its passes, cooldowns, skip days, pass count, and any attempt in progress carry on, and a spelling task's new week's setup moves with it. Each step is taken back when a later one fails, and nothing is renamed.

A name is at most 40 characters, has no space at either end, and has no `/`, because the task's address could not hold one. Any other characters are allowed. A name is taken when another task of the same type has it, or when attempts are still stored under it with that type, from a task that is no longer in the policy. Case is ignored, so `Sums` is taken by `sums`, except that a rename may change only the case of the task's own name. `bin/rm-attempts --task <name> --type <type>` removes the stored attempts that hold a name.

A task's file name in `tasks.d` comes from its name. It is lower-cased, and an accented letter is folded to its closest ASCII letter or letters, such as `é` to `e` and `ß` to `ss`. ASCII letters, digits, and `-` are kept, and every run of any other characters becomes one `_`. So `Café Sums` is `cafe_sums.yaml`, `year-3 spelling` is `year-3_spelling.yaml`, and `Week 3 — Times Tables!` is `week_3_times_tables_.yaml`. When that name is already used in `tasks.d`, as `.yaml` or `.yml`, `.2`, `.3`, and so on is added before `.yaml`, taking the first that is free, such as `sums.2.yaml`. On a rename, the task's own file is not a clash.

### Common task attributes

Every task takes these fields, whatever its type. Its type is the key above its name, not a field. Any other field on a task fails the load, and the previous policy stays in force.

| Field | Default | Value |
| --- | --- | --- |
| `group` or `groups` | Required | The client group the task is assigned to with `group`, or a list of one or more with `groups`. Use one of the two, not both. `default` means the implicit client group. |
| `pass_cooldown` | 1 | Household days after a pass before the task is offered again. A task is never offered again on the day it was passed, so 0 and 1 both mean the next day, and leaving it out is the same as 1. |
| `failure_cooldown` | No wait | Household days after a failure before the task is offered again. |
| `available_from` | Available now | The first household day the task can be offered in yyyy-mm-dd format. |
| `due_date` | No due date | The household day from which the task is required, until the group has passed it once, at any time. A practice pass does not count. Use yyyy-mm-dd format |
| `max_skips` | No limit | The number of skip days since the last pass at which the task becomes required. A skip is counted at most once per day. |
| `max_passes` | No limit | The maximum number of times that the task may be successfully completed by the group. Once the task has been completed enough times, it's educational value is assumed to have diminished to the point that it is not worth the child repeating it again. Practice passes do not count, and the task still opens from a bookmark. |
| `body` | `{}` | The settings for the task's type. A mapping. |

Dates are household dates written `2026-10-31`. Cooldowns, `max_skips`, and `max_passes` are whole numbers, zero or more. Leaving out an optional field leaves that rule off. The load fails for a missing required field, an unknown client group, a group listed twice, a date in another form, and a negative or fractional number. The error names the task and the field.

A cooldown of N days ends N day boundaries after the household day the attempt finished. 0 is the same day, and 1 is the next day. Only the group's last finished attempt counts. A pass starts `pass_cooldown`, a failure starts `failure_cooldown`, and an abandonment starts neither. A task passed today is not offered again today, whatever its `pass_cooldown`.

A skip day is a household day on which the group failed or abandoned the task, or started an attempt and left it unfinished. Several failures, abandonments, or unfinished attempts on one day are one skip day. An unfinished attempt counts for the day it started, from the next day on, whether or not he opens the task again, so closing the browser is not a way round `max_skips`. The count starts again from zero after each pass. The task becomes required once the skip days since the last pass, before today, reach `max_skips`, so a skip earlier today does not count until tomorrow. A `max_skips` of 0 makes the task required on every day it is offered.

Practice attempts, described below, count for none of these rules: they start no cooldown, are not skip days, do not count toward `max_passes`, and do not clear a due date.

A task is offered to a group only when it is assigned to that group, today is on or after `available_from`, the group has fewer than `max_passes` passes, the cooldown has ended, and the group has not passed it today. A task that is not offered is never required, so a task at its pass limit, still cooling down, or passed today, is not required by its due date or its skip days. A pass that finishes after `max_passes` was lowered is still recorded. A `max_passes` of 0 never offers the task.

`available_from`, `due_date`, `max_skips`, and `max_passes` do nothing on a task whose type is `parent_check`. That type is never required. Assignment and cooldowns still apply to it.

```yaml
tasks:
  spelling:
    term-4-spelling:
      groups: [younger, older]
      pass_cooldown: 1
      failure_cooldown: 0
      available_from: 2026-10-05
      due_date: 2026-12-11
      max_skips: 2
      max_passes: 20
```

This spelling task is first offered on 5 October. After a pass it rests until the next day. After a failure it can be tried again at once. Two skip days since the last pass make it required, and from 11 December it is required until the group has passed it. After 20 passes it is not offered again. `younger` and `older` each keep their own cooldowns, skip days, and passes, so a pass by `older` does nothing for `younger`.

### Task sets

The rules use four sets of tasks, worked out for one client group on one household day.

- **Configured tasks** are every task assigned to the group, other than `parent_check`, whatever their dates, cooldowns, and limits.
- **Required tasks** are the offered tasks that are due and never passed, or whose skip days since the last pass have reached `max_skips`.
- **Potential tasks** are the other offered tasks. A task whose `available_from` is still in the future is never offered.
- **Available tasks** are the required tasks while there are any, and otherwise the potential tasks.

Each attempt is stored with the set its task was in when the attempt started: **required**, **potential**, or **practice**. Practice means the task was in neither the required set nor the potential set, such as a repeat of a task passed today, a task cooling down, a task at `max_passes`, or a task before its `available_from`. An attempt stays in the set it started in until it finishes, including through a reload. A parent check is stored in its own set, **parent check**.

### Today's score

The score is what `tasks_required` compares with `required`.

- A required pass scores one point on the household day it passed.
- A potential pass scores one point on the day it passed, but only while no task is required. While a required task is outstanding, the point waits. It counts once the required tasks have been passed, or are cooling down after a failure.
- No task scores more than once on a household day, whatever mix of required, potential, and practice passes it has.
- A practice pass scores nothing.
- Each parent check scores one point on the day it was recorded, even several in one day, and even while a required task is outstanding.

So he can do the easier tasks first. With parts of speech due today, spelling and addition not required, and `tasks_required` of 2, passing spelling and addition scores nothing yet. If parts of speech has `failure_cooldown: 1` and he fails it, it is no longer required today, and the score becomes 2. Passing it instead makes the score 3. Without a failure cooldown, a failed task stays required, and only parent checks add to the score that day. A reload that makes another task required stops the waiting points counting again until that task is cleared. Once every task he can do is passed or cooling down, nothing he does adds a point that day. Only a parent check does.

### The picker and the selector

`/tasks/next` is the picker. It opens an available task. It prefers a task that has never been passed, then the one whose last pass is oldest. Candidates that tie rotate in order of name, then type. A redirect to `revision_task`, and "Next task" on the end screen of a quiz, go to the picker, so his revision keeps its variety. "Next task" is shown only while a task is available, and "All done for now" otherwise.

`/tasks/choose` is the task selector. Opening it does not move the picker's rotation, and nothing on it changes which attempts score. It has up to three sections, worked out for his client group on the household day:

| Section | Buttons | What is in it | Order |
|---------|---------|---------------|-------|
| Choose a task | Blue | The available tasks: the required tasks while any is required, otherwise the potential tasks. | The picker's order |
| After These | Teal | The potential tasks while any task is required. With nothing required they are the available tasks, so this section is empty. | The picker's order |
| Extra Practice | Purple | Every other task assigned to the group: one passed today, cooling down after a pass or a failure, or at `max_passes`. A task before its `available_from` is left out, though its URL still opens it as practice. | Name, then type |

A `parent_check` task and a task assigned to another group are in no section. A section with no tasks is not shown. A button shows the task's name, with its type in brackets when another task has the same name, such as `week-1 (skip counting)`. After These says "These count once the tasks above are done." and Extra Practice says "Practice is just for fun. It doesn't count toward your internet time today." Each opens and closes from its heading, a button that Tab reaches and Enter or Space toggles, over 500ms with swing easing, the parent portal's timing, or at once when the browser asks for reduced motion. Both start closed each time the page opens, and a closed section's buttons are skipped by Tab. Opening a task from any section is the same as opening its URL, so its attempt is required, potential, or practice by the rules above.

When exactly one task is available and After These and Extra Practice are both empty, the selector opens that task straight away. When nothing is available, the picker and the selector both say "There is nothing to revise right now." with Extra Practice open beneath when it has a task. The picker and the selector have one part after `/tasks/` and a task's address has two, so a task named `next` or `choose` is at `/tasks/<type>/next` or `/tasks/<type>/choose`.

When an end screen says "All done for now" and Extra Practice has a task, it also shows an "Extra Practice" link to the selector, which then has Extra Practice open. After a pass that is counting down to go back to the page he was sent away from, pressing it stops the countdown, as "Next task" does.

### Quiz pages that don't count right now

An attempt counts right now when it is required, or potential while no task is required. A practice attempt, and a potential one while a task is required, don't. Which it is is decided when the quiz page loads. A quiz whose attempt doesn't count right now uses the practice palette: purple accents on its buttons, links, timer bar, highlights, selections, and drag tiles, on a light purple page, with right and wrong still green and red. Near the top of every screen, including the spelling missed-words screen after a give-up, a practice attempt says "Practice: this won't count toward internet time today." and a waiting potential attempt says "This counts once your other tasks are done." A quiz whose attempt counts looks as it always has. The palette follows the attempt, not how he reached it, so a bookmark to a task passed today is purple too. A page already showing keeps its palette until it is loaded again. The selector, the picker's pages, and the plain revision task page always use the standard palette.

The task pages' colours are custom properties in `policy/child_page.py`, with the standard and practice values side by side, chosen by `data-palette="practice"` on the page. Every task page, and `/quiz`, shows the Daywarden owl as its tab icon, served at `/favicon.png` without a parent session. The proxy's "Not allowed" page carries its own small copy of the owl inside the page, so showing it makes no request.

### Direct task URLs

Any configured task opens at its own URL, `/tasks/<type>/<name>`, such as a bookmark of `https://garden:8084/tasks/spelling/spelling`, whatever the task sets say: a task passed today, cooling down, at `max_passes`, before its `available_from`, or optional while a required task is outstanding. The page serves its quiz requests, and its audio under `/tasks/<type>/<name>/audio/`. A type and name that is not a task, including the right name with the wrong type and an address in the form before S012 such as `/tasks/spelling`, a task assigned to another client group, and a `parent_check` task send him to the picker. Nothing a child sends records a parent check.

### Try a different task

"Try a different task" gives up the attempt and opens the selector, which lists every available task, including the one he just left. Spelling shows its missed words first, and "Continue" goes to the selector. A required attempt cannot be given up while its task is the only required task. The page says "This task has to be finished before another one." and the attempt stays in progress. A potential or practice attempt can always be given up.

### Coming back to a task he gave up

When he opens a task within an hour of giving it up, on the household day the attempt started, the given-up attempt carries on, however he opens it: the selector, the picker, "Next task", or a bookmark. His count, run, and earlier answers are as he left them, and the question showing when he gave up stays a timeout. The hour is the quizzes' idle limit, counted from the give-up. Only the task's newest attempt is carried on. A carried-on attempt is in progress again, so it is not a skip day, and it keeps the set it started in. Giving it up again starts the hour again. After the hour, or on a later day, a new attempt starts. A give-up that ended in a pass or a failure, which spelling and skip counting allow when closing the open question decides the result, is finished and is not carried on. The parent's attempt page lists each time he gave the attempt up and came back.

### An attempt belongs to one day

An attempt left in progress, for example when he closed the tab partway through, carries on only on the household day it started. When he opens that task on a later day, the old attempt is closed as unfinished and a new one starts in the set the task is in now. Like an abandonment, an unfinished attempt scores nothing, starts no cooldown, and does not count toward `max_passes`, and it is a skip day for the day it started. A quiz already on the screen when the day ends carries on, and a pass scores on the day it passes. `/parent/attempts` shows an attempt from an earlier day that was never finished as Unfinished.

### Parent checks and the attempts page

An authenticated parent records a `parent_check` pass for a client group from `/parent/attempts` in the parent portal. That pass scores one point and is listed with the group's other attempts. The child has no request that records one. For the chosen client group, `/parent/attempts` shows today's score, which is the one the rules use at that moment, the required tasks still outstanding, the potential tasks still available, and the potential passes waiting on the required tasks. Each attempt there, and the attempt page it opens, shows its task's name and the type stored with it, and says whether it was Required, Potential, Practice, or a Parent check. A task named in the summary is written `<type>/<name>`. A parent check is stored with the type `parent_check`, under the name of the group's `parent_check` task, or `parent_check` when it has none.

### Arithmetic tasks

An `arithmetic` task is a timed quiz. Its `body` is checked when the file is loaded. A bad body fails the load, the previous policy stays in force, and the error names the task and the field.

| Field | Required | Value |
| --- | --- | --- |
| `operation` | Yes | `addition`, `subtraction`, `multiplication`, or `division`. |
| `max_timeout` | Yes | The time for the first question. A duration greater than zero. |
| `min_timeout` | Yes | The time once `correct_answers_required - 1` answers are right. Greater than zero and no longer than `max_timeout`. |
| `correct_answers_required` | Yes | The number of right answers that pass the attempt. 1 or more. |
| `operands` | Yes | The numbers the right-hand number `n` can be, and `m` too when `first` is left out. |
| `first` | No | The numbers the left-hand number `m` can be, such as a single `7` to drill the seven times table. An empty list is an error. |
| `practice_required` | No | `true` makes a finished practice walk (S039) the only way into the quiz on each attempt: Start is disabled and the server asks no question until a walk has been taken to its end. Defaults to `false`. Any other value, or `true` with fewer than 5 values in `operands`, fails the load. |
| `practice_fallback` | No | How many values of `n` practice mode falls back after a miss. A whole number, 1 or more. Defaults to 3. Any other value fails the load. |

A duration is a whole number with `h`, `m`, `s`, or `ms`, such as `10s` or `7500ms`. A bare number such as `10` is an error. Each list entry is either one `value` or an inclusive `from` and `to`, such as `- { from: 3, to: 9 }`. Operands are whole numbers, 0 or more. A value may appear once in a list. A repeated value, overlapping ranges, `from` above `to`, an entry with both `value` and `from`, and any other field are errors. An entry may still have the `weight` that lists had before S037, which loads and is ignored. `first` and `operands` are separate lists, so the same value may appear in both.

```yaml
tasks:
  arithmetic:
    sums:
      group: younger
      pass_cooldown: 1
      body:
        operation: addition
        max_timeout: 10s
        min_timeout: 4s
        correct_answers_required: 20
        operands:
          - { from: 1, to: 10 }
```

Each operation asks a question built from `m` and `n`, with the signs used on paper:

| `operation` | Question | Answer | A draw of 6 and 7 asks |
| --- | --- | --- | --- |
| `addition` | `m + n =` | `m + n` | `6 + 7 =`, answer 13 |
| `subtraction` | `(m + n) − m =` | `n` | `13 − 6 =`, answer 7 |
| `multiplication` | `m × n =` | `m × n` | `6 × 7 =`, answer 42 |
| `division` | `(m × n) ÷ m =` | `n` | `42 ÷ 6 =`, answer 7 |

So `first` sets the number taken away or divided by in subtraction and division, such as a single `7` for every question to take away or divide by 7. Division cannot divide by 0, so a division task with a 0 in the list `m` is drawn from, `first`, or `operands` when there is no `first`, as a `value` or inside a range, fails the load, naming the task and the field. A 0 in `operands` with a `first` free of 0 is allowed, and asks questions such as `0 ÷ 7 =`.

The lists set which facts can be asked: every `m` in `first`, or in `operands` when there is no `first`, with every `n` in `operands`. A fact is the ordered pair under its operation, so `6 + 7` and `7 + 6` are different facts. Which fact is asked is weighted from his record, kept for each client group across every arithmetic task: a fact asked less often comes up more, every fact gets its turn, and a fact he missed lately or answers slowly comes up more until he has it. An attempt's own answers never change its own draws, so a miss comes up more from the next attempt on. Story S037 gives the formulas, and the parent portal's facts page shows each fact's figures and weight. None of the last three questions in the attempt is asked again while another question is possible. After `k` right answers the time allowed is `max_timeout * (min_timeout / max_timeout) ^ (k / (correct_answers_required - 1))`. Wrong answers and timeouts do not shorten it.

The server issues each question, times it from that moment, and judges the answer. An answer it receives more than half a second after the time allowed is a timeout, whatever it says. When the timer bar runs out, the page sends what is in the box: the right answer is correct, and anything else is a timeout. Reaching `correct_answers_required` passes the attempt at that answer. Wrong answers never fail it.

Progress is stored on the attempt as each answer is recorded. A reload records the question that was showing as a timeout and returns to the start screen with the same count. Coming back more than an hour after the last page load, question, or answer starts the same attempt again from zero, with the task settings in force then. The earlier questions stay in the record as an expired run. A run in progress keeps the settings it started with when the policy file is edited.

The attempt `detail` holds `settings`, `runs`, `questions`, and `last_activity`. Each question has its `run`, `m`, `n`, the `question` as shown, the `expected` answer, his `answer`, the `outcome` (`correct`, `incorrect`, or `timeout`), `allowed_ms`, `taken_ms`, and the household-local `issued` time. A walk in practice mode is stored apart from them, under `practice`.

**Practice mode.** A task with 5 or more values in `operands` shows a small "Practice" button at the bottom right of the start screen and the question screen. After a confirmation that quiz progress will be reset, practice closes a question showing as a timeout and starts a new run on the same attempt, so the quiz is back at zero. It is allowed when the task is the only required one, and it never passes the attempt, scores anything, or abandons it. Reloading, closing the page, or giving up in the middle of a walk ends it, and coming back lands on the start screen with the score at zero.

Practice is a walk through one number's table. `m` is the value in `first` (or in `operands` when there is no `first`) whose facts with the task's `n` values have the highest total weight in his record, as the facts page shows them, counting this attempt's answers so far. A fact never asked weighs 1, and a tie is broken at random. The walk goes through the `n` values in increasing order, two steps up and one step down, asking `n` values 1 to 10 as 1, 2, 1, 2, 3, 2, 3, 4, 3, ... 9, 10, 9, 10. It starts and ends with a single step up and back, so with `N` values of `n` it has `3N - 2` questions. Each allows `max_timeout`. A right answer plays the correct sound and moves on, with the question and its answer, such as `7 + 2 = 9`, left above the next question to fade over 3 seconds. A wrong answer or a timeout plays its sound and falls back: the walk starts again `practice_fallback` values of `n` below the one missed, or from the first, with a single step up and back, and the right answer is never shown. There is no limit on how many times it falls back. Reaching the end of the walk returns to the start screen with the quiz at zero. Story S039 has the details. With `practice_required: true` (S042) no quiz question is asked on an attempt until one of its walks has ended as finished.

Each walk is stored on the attempt's `detail` under `practice`, with the `run` it was started in, `operation`, `m`, `length`, `fallback`, `started`, the position of the `next` question, `ended` (`finished`, or `left` when he left it) once it has ended, and its `questions`. A question has its `position` in the walk, `m`, `n`, the `question` as shown, the `expected` answer, his `answer`, the `outcome`, `allowed_ms`, `taken_ms`, and `issued`. Practice answers are never among the attempt's `questions`, so they count in no figure: not the attempt figures, not the facts page, and not the all-time figures and weights. The attempt page lists each walk under Practice.

The quiz talks to the server by posting to its own task URL, `?do=visit`, `?do=question`, and `?do=answer`, so the rule that lets the task page load also lets the quiz run. A plain GET of the page changes nothing on the attempt. A revision redirect also catches the browser's background requests, such as favicons and telemetry, and a browser that follows one fetches the task page without showing it. Only the page's own `?do=visit`, sent when it loads in a tab, counts as a reload.

### Skip counting tasks

A `skip_counting` task shows a row of numbers that count up or down by the same step, with some boxes left blank for him to fill in. Its `body` is checked when the file is loaded, the same way as an arithmetic body. Every field is optional.

| Field | Default | Value |
| --- | --- | --- |
| `sequence_length` | 8 | Numbers in each sequence, 4 to 12. |
| `completed` | 3 | Numbers filled in, 2 to `sequence_length - 1`. |
| `consecutive` | `true` | When true, at least two filled-in numbers are next to each other. |
| `multiples_only` | `false` | When true, every number is a multiple of the difference's size, for a difference that does not set its own. |
| `difference` | 2, 5, 10, 25, 100, and their negatives, weight 1 each, with the maximums below | The weighted list of common differences. A negative difference counts down. |
| `minimum_value` | 1 | The lowest number in a box, for a difference that does not set its own. It may be zero or negative. |
| `maximum_value` | 999 | The highest number in a box, for a difference that does not set its own. Greater than `minimum_value`. |
| `timeout` | `3m` | The time for each question, a duration as for arithmetic. |
| `correct_answers_required` | Worked out below | The points needed to pass. 1 or more. |
| `minimum_questions` | `correct_answers_required` | Questions he must finish before the attempt can pass or fail early. |
| `maximum_questions` | Not set | Questions after which the attempt ends. Without it, the attempt cannot fail. |

When `correct_answers_required` is left out, it is the larger of 8 and `ceil(0.8 × minimum_questions)`, or 8 when `minimum_questions` is also left out, and no more than `maximum_questions`. `minimum_questions` then defaults to `correct_answers_required`.

`difference` entries follow the arithmetic `operands` rules, except that values may be negative, zero is not allowed, and each entry needs a `weight`, a whole number 1 or more, which every difference in its range gets in full. A range that includes 0 is an error, so both directions are two ranges, such as `{ from: -5, to: -1 }` and `{ from: 1, to: 5 }`. An entry may also set its own `minimum_value`, `maximum_value`, and `multiples_only`, which replace the body's for every difference in that entry, such as `{ value: 2, weight: 1, maximum_value: 99 }` or `{ value: 25, weight: 1, multiples_only: true }`. Any of the three an entry leaves out comes from the body. Its maximum must be greater than its minimum. An entry's range may go outside the body's. Each box is wide enough for the longest number any difference allows.

The default list caps counting by 2 at 99, by 5 at 199, and by 10 at 499, in both directions. Counting by 25 and 100 uses `maximum_value`. Counting by 25 and -25 always starts on a multiple of 25. The other defaults use the body's `multiples_only`. When `maximum_value` is lower than a cap, the lower one wins, so a parent who narrows the range is never overridden by a default they did not write. Every default difference uses `minimum_value`. A `minimum_value` at or above a cap fails the load, and the error says to write a difference list. The load also fails when `minimum_questions` or `correct_answers_required` is more than `maximum_questions`. It fails when one difference allows fewer than 3 distinct sequences in its range, with the error naming that difference. It fails when all the differences together allow fewer sequences than `maximum_questions`, or than the larger of `correct_answers_required` and `minimum_questions` when there is no maximum. Counting by 100 with 8 numbers between 1 and 999 starts anywhere from 1 to 299. With `multiples_only` it can only start on 100 or 200, so the load fails.

```yaml
tasks:
  skip_counting:
    skip-counting:
      group: younger
      pass_cooldown: 1
      failure_cooldown: 0
      body:
        sequence_length: 10
        completed: 4
        minimum_value: 0
        maximum_value: 200
        difference:
          - { value: 2, weight: 3, maximum_value: 60 }
          - { value: 5, weight: 2 }
          - { value: -2, weight: 3, maximum_value: 60 }
          - { value: -5, weight: 2 }
        minimum_questions: 10
        maximum_questions: 15
        timeout: 2m
```

Each question draws a difference, leaving out the differences of the last two questions, and the rest keep their weights. With two differences they alternate. With one, every question uses it. The start is drawn evenly from every start that keeps the sequence in range, leaving out the last two starts used with that difference. The filled-in positions are drawn evenly from every set that meets `consecutive`.

He has three tries. A right answer scores 1 point on the first try, 0.5 on the second, and 0.25 on the third. After a wrong try the page says how many boxes are wrong. After the second, the boxes he got right lock in black and the wrong ones turn red. A wrong third try scores 0 and shows the answer for 10 seconds. Enter skips ahead after 3 seconds. The timer runs for the whole question and is not reset by a try. When it runs out, the page sends what is in the boxes: every box right scores for the try he was on, and anything else is a timeout. The server judges each try from its own clock, with the same half-second allowance as arithmetic, and refuses a fourth try or a try with a blank box.

The attempt passes when his points reach `correct_answers_required` and at least `minimum_questions` questions are finished. With `maximum_questions`, it fails when that many are finished without a pass, or once at least `minimum_questions` are finished and full marks on every question left could not reach the points. A failure uses `failure_cooldown` and counts as a skip day. Without `maximum_questions` the attempt never fails. A question left showing on a reload or a give-up is a timeout. When that is what passes or fails the attempt, the pass or failure is recorded rather than an abandonment.

The attempt `detail` holds `settings`, `runs`, `last_activity`, and `questions`. Each question has its `run`, `difference`, `start`, the full `sequence`, the `filled` positions, every try in `tries` (his `entries` in the blank boxes left to right, the number `wrong`, whether it was `expired`, and `received_ms` from issue), the `outcome`, the `correct_try`, the `points`, `allowed_ms`, and the household-local `issued` time. Resume and expiry work as for arithmetic.

### Parts of speech tasks

A `parts_of_speech` task draws sentences from named **sentence pools**. Each pool is a YAML file under `parts_of_speech_pools/` beside the root policy file. The file name is a stable id; the pool's user-visible `name` is what tasks list. Only pools a task names are loaded into the running policy. Unused pool files are left alone. Two pools with the same user-visible name are a load error that names both files. Pools are edited in the parent portal under Asset Administration › Parts of Speech Pools, `/parent/assets/parts-of-speech-pools`, and may still be written by hand. That list shows every pool file, used or not, with its level of difficulty and how many sentences it has. New pool asks for a name and writes an empty pool at once, as `name: <name>` and `sentences: []`, in a file whose id comes from the name, such as `year-3-basics.yaml`; a task can name it once it has sentences. A pool's page, `/parent/assets/parts-of-speech-pools/<id>`, edits its level of difficulty and its sentences with the sentence editor, and saves as a task page does: checked with every task that names the pool, and the pool itself checked as the load would check it even when no task names it yet, then applied and committed as `saved parts of speech pool <name>`. A save writes only the sentences that changed, tidies their part names as a task page did, writes a pool's `level_of_difficulty` only when it is not 1 and a sentence's only when it differs from the pool's. Rename changes the pool's `name` and the name in every `parts_of_speech` task that lists it, in one commit, so those tasks keep using it. Delete removes the file, and is refused while any `parts_of_speech` task lists the pool. Names are compared without regard to case, so a pool cannot be made or renamed to another pool's name.

A parts of speech task's page, `/parent/tasks/parts_of_speech/<name>`, does not edit sentences. It sets `timeout`, `correct_answers_required`, `minimum_questions`, and `maximum_questions`, chooses `pools` from every available pool, used or not, and builds the `parts_of_speech` filter as an ordered list the parent can add to, remove from, and reorder. Empty question boxes show the defaults below for the runnable size of the pools chosen on the page, and follow them as they change. Save writes `timeout`, `pools`, `parts_of_speech` when the filter is not empty, and the question fields when set, and removes a cleared field so its default applies; a list left as it was keeps its text exactly, and a filter that is written has every name tidied as a pool sentence's row names are. No pool, an empty filter name, one over 20 characters, or two that differ only in case stop the save on the page, and any value the load would refuse is refused with its reason and nothing is written. Create New Task has the same controls once the name and type are locked in, and the new task names the chosen pools. A run in progress keeps the pools, filter, and targets it started with.

A task that still has inline `body.sentences` is rewritten on check or load: the service creates a pool named `<task name> sentences` (with a ` 2` suffix when that name is taken), moves the sentences into it, sets `pools` to that name, and removes `sentences`. A per-sentence `timeout` becomes `level_of_difficulty` of `clamp(sentence_timeout / task_timeout, 0.5, 10)`, omitted when the result is 1. After that migration, a hand-written `sentences` field is a load error.

| Field | Default | Value |
| --- | --- | --- |
| `pools` | Required | One or more pool names. Order does not affect selection. |
| `timeout` | `90s` | Base time for a sentence. A duration greater than zero, as for arithmetic. |
| `parts_of_speech` | Omitted | When set, one or more part names: the rows every sentence in the run uses, in this order. When omitted, each sentence uses the parts it defines in its pool. |
| `correct_answers_required` | Below | Points needed to pass. A whole number from 1 to the runnable size. |
| `minimum_questions` | `correct_answers_required` | Questions finished before a pass or an early failure. From 1 to the runnable size. May be greater than `correct_answers_required`. |
| `maximum_questions` | The runnable size | Questions after which the attempt fails if it has not passed. From the larger of `minimum_questions` and `correct_answers_required` through the runnable size. |

The **runnable size** is the number of sentences across the named pools. Every sentence in those pools is eligible, including one whose `parts` share no name with a set `parts_of_speech` filter. Defaults when a field is left out, with `size` the runnable size: `correct_answers_required` is `min(7, ceil(0.7 × size))`, then `minimum_questions` is that value, then `maximum_questions` is `size`. Each default is never above `size` or below 1 when `size` ≥ 1.

Each pool file has these fields.

| Field | Default | Value |
| --- | --- | --- |
| `name` | Required | The user-visible name tasks list under `pools`. |
| `level_of_difficulty` | `1` | A number from 0.5 through 10. Multiplies the task's `timeout` for sentences that do not set their own. |
| `sentences` | Required | A list of one or more sentences. |

Each sentence in a pool has these fields.

| Field | Default | Value |
| --- | --- | --- |
| `sentence` | Required | The sentence text, with at least one word in it. |
| `parts` | Required | A mapping from part of speech name to a list of words from the sentence. At least one part. |
| `level_of_difficulty` | The pool's | From 0.5 through 10. Replaces the pool's difficulty for this sentence only. There is no per-sentence `timeout`. |

```yaml
# parts_of_speech_pools/year-3-basics.yaml
name: Year 3 basics
level_of_difficulty: 1
sentences:
  - sentence: "The quick, brown fox jumped over the lazy dog."
    parts:
      noun: [fox, dog]
      verb: [jumped]
      adjective: [quick, brown, lazy]
  - sentence: "Dry the dishes with a dry towel."
    level_of_difficulty: 2
    parts:
      verb: ["dry[1]"]
      noun: [dishes, towel]
      adjective: ["dry[2]"]
```

```yaml
tasks:
  parts_of_speech:
    parts-of-speech-1:
      group: younger
      pass_cooldown: 21
      failure_cooldown: 1
      body:
        pools: [Year 3 basics]
        timeout: 45s
        parts_of_speech: [noun, verb, adjective]
```

The time allowed for a sentence is `ceil(difficulty × task_timeout)` as a whole number of seconds, then the usual half-second network allowance. With task `timeout: 60s`, a pool at difficulty `1.5` and no sentence override gives 90 seconds; a sentence at `0.5` gives 30 seconds. Tries and reloads do not move the deadline.

When the task sets `parts_of_speech`, every question shows exactly those rows in that order. Words the pool lists under another part belong in no row. A filtered part the sentence does not use is still shown as an empty row. A sentence whose pool parts share no name with the filter is still asked; every filter row is empty and every word belongs in no row. When the task omits `parts_of_speech`, each question's rows are that sentence's parts in pool order.

Part names are the parent's choice, such as `noun`, `proper noun`, or `Doing words`. A name is at most 20 characters, and two names in one sentence (or in the task filter) may not differ only in case. Each sentence lists only the parts it asks about. Words left out of the table belong in no row. A part may be `[]`, which shows a row where nothing belongs. A sentence must still list at least one word somewhere.

A word is a run of letters and digits. An apostrophe (`'` or `’`) or a hyphen with a letter or digit on both sides joins the runs either side into one word, so `don't`, `o'clock`, `well-known`, and `café` are each one word. Spaces, commas, full stops, quotation marks, dashes, and an apostrophe at the start or end of a word, as in `the dogs' bowls`, are punctuation. Punctuation is shown in the sentence as written but is never sorted. Words are compared without regard to case, and `’` is the same as `'`.

An entry in a part's list is one word from the sentence, optionally followed by occurrence numbers in square brackets. Occurrences count from 1 in sentence order. `dry` is the same as `dry[1]`. `dry[2]` is the second `dry`, and `the[1,2]` puts both occurrences of `the` in one part. Spaces around the word, the brackets, and the numbers are ignored. Each occurrence may be listed once in the whole table. Phrases such as `ice cream` cannot be one entry. In YAML, quote an entry with brackets or a comma inside `[...]`, as in `["dry[1]"]`. YAML reads an unquoted `yes`, `no`, `on`, `off`, or number as something other than text, so write `["yes"]` or `["3"]`. A part with nothing after it is not a list; write `adverb: []`.

The load fails, and the previous policy stays in force, for any of these. The error names the task and the field, pool, or sentence entry, such as `task 'parts_of_speech/parts-of-speech-1': body.pool 'Year 3 basics' sentences entry 2: parts.adjective: "dry[3]": the sentence has only 2 of "dry"`.

- A task that names no pools, an unknown pool, or a pool with no sentences; two pools with the same user-visible name.
- A `parts_of_speech` filter entry that is empty, longer than 20 characters, or the same as another apart from case.
- `correct_answers_required`, `minimum_questions`, or `maximum_questions` outside the ranges above, or a `timeout` of zero or a bare number.
- `level_of_difficulty` on a pool or sentence outside 0.5 through 10.
- Inline `body.sentences`, or a sentence that still has `timeout`, after migration.
- A sentence without `sentence` or `parts`, an empty `parts`, a sentence with no words, or parts that list no word; bad entries, occurrences, or part names, as before.

A run never asks the same sentence twice. Each new question is chosen uniformly at random from the runnable sentences not yet asked. The start and question screens show his points against the pass mark, and how many questions are finished toward `minimum_questions` and `maximum_questions`, such as "0 / 7 points", "7 points to pass", and "Question 1 of 10", without implying every runnable sentence will be asked. The question screen says "Sort the words into the table" above the sentence, with the table, a feedback line, a large Submit button, and a timer bar. Sorting, tries, points (1 / 0.5 / 0.25), sounds, red marks, the answer display, reload within the deadline, and give-up work as before against the rows this task defines.

The attempt **passes** when his points are at least `correct_answers_required` and the number of finished questions is at least `minimum_questions`. That counts toward today's revision and shows "Well done". The attempt **fails**, with `failure_cooldown` and a skip day, when his points are still under `correct_answers_required` and any of these holds: finished questions have reached `maximum_questions`; no unseen runnable sentence remains; or at least `minimum_questions` are finished and even full marks on every remaining unseen sentence could not reach `correct_answers_required`. After a failure the page says the run is finished with his points and the pass mark.

A run in progress keeps the sentences, difficulties, filter rows, and targets it started with after a policy edit. His next run uses the new settings. The attempt `detail` holds `settings` (a snapshot with resolved sentences and targets), `runs` (each with its `asked` indexes), `last_activity`, and `questions`. Each question has its `run`, its `index` in the snapshotted sentences, the `sentence`, its `parts` in order, the `words` with the `part` each belongs in (or `null`), every try in `tries`, the `outcome`, the `correct_try`, the `points`, `allowed_ms`, and the household-local `issued` time.

### Capitalisation tasks

A `capitalisation` task draws sentences from named **capitalisation pools**. Each pool is a YAML file under `capitalisation_pools/` beside the root policy file, stored, named, loaded, and identified as a parts of speech pool is: the file name is a stable id, the pool's user-visible `name` is what tasks list, only pools a `capitalisation` task names are loaded, and two pools with the same name are a load error that names both files. They are edited in the parent portal under Asset Administration › Capitalisation Pools, `/parent/assets/capitalisation-pools`, which lists, makes, renames, and deletes them as the parts of speech pool pages do, and saves a changed pool as `saved capitalisation pool <name>`; they may still be written by hand. A capitalisation task's page, `/parent/tasks/capitalisation/<name>`, edits its settings and pools.

A pool has `name`, `level_of_difficulty` (0.5 through 10, default 1), and `sentences`. Each sentence is a string, or a mapping with `sentence` and `level_of_difficulty`, which overrides the pool's. Write each sentence as it should be capitalised.

```yaml
# capitalisation_pools/names-and-places.yaml
name: Names and places
level_of_difficulty: 1
sentences:
  - On Tuesday, Mia and I flew to Sydney.
  - sentence: Dr Patel works at NASA in the United States.
    level_of_difficulty: 1.5
```

A **word** is a run of characters between spaces. Punctuation stays part of its word, so `Sydney.` and `Mia's` are each one word. A word **has a capital** when any of its letters is upper case. A sentence must have at least one such word, and the same sentence may not be in a pool twice, whatever the case of its letters.

A task's `body` has these fields. They are the parts of speech task's, as above, except that `timeout` defaults to `60s` and there is no `parts_of_speech` filter. `correct_answers_required`, `minimum_questions`, `maximum_questions`, the runnable size, and the load errors for them are as in parts of speech tasks. A sentence's time is its level of difficulty times `timeout`, rounded up to whole seconds, so `level_of_difficulty: 1.5` with the default gets 90 seconds.

| Field | Default | Meaning |
| --- | --- | --- |
| `pools` | Required | One or more pool names. |
| `timeout` | `60s` | Base time for a sentence. |
| `correct_answers_required` | As parts of speech | Points needed to pass. |
| `minimum_questions` | `correct_answers_required` | Questions finished before a pass or an early failure. |
| `maximum_questions` | The runnable size | Questions after which the attempt fails if it has not passed. |
| `help_points` | All points | Which points the child's Help page shows: a list of one or more of `first_word`, `i`, `people`, `pets`, `places`, `days`, `months`, `holidays`, `titles`, `capitals`, and `many_rules`. They show in that order whatever order is written. An empty list, an unknown point, or a point listed twice fails the load. The parent portal's task page has a Help points check box for each point. Choosing every point removes the field. |

```yaml
tasks:
  capitalisation:
    capitals-1:
      group: younger
      body:
        pools: [Names and places]
        timeout: 60s
```

The load fails, and the previous policy stays in force, for two pools with the same name, a task that names an unknown pool, a pool with no sentences, an empty sentence, a sentence with no capital, the same sentence twice in one pool, or a `level_of_difficulty` outside 0.5 through 10. The error names the pool, and the sentence where there is one.

The run, its end conditions, and the time follow parts of speech tasks. The question shows the sentence in large lower case text, with "Click the words that need a capital letter". The first word and `I` are lower case too. A word with a letter is shaded light grey under the mouse; a word with no letter, such as `—` or `3`, cannot be clicked. Clicking a word shows it as the pool spells it, in blue, and clicking it again puts it back. A word with no capital in the pool shows with only its first letter capitalised. He submits with Submit or Enter, which do nothing when no word is clicked or nothing has changed since his last wrong try. A sentence is right when the words he clicked are exactly the words with a capital in the pool, compared by position. He has three tries worth 1, 0.5, and 0.25 points. After a wrong first or second try the page says how many clicked words should not have capitals and how many capitals he missed, and his clicks stay as they were. After a wrong third try, or when the timer empties, every word is shown as the pool spells it: a word with a capital that he clicked is blue, a word he clicked that has none and a word with a capital he did not click are red, and the rest are black. "Next Question" and Enter are ignored for the first 3 seconds of the answer. The attempt `detail` is as for parts of speech, except that `settings` holds each sentence's `sentence` and `level_of_difficulty`, and a question's `words` hold each word as the pool spells it and whether it has a `capital`, and each try holds its `clicks`, the positions of the words he clicked.

### Sentence types tasks

A `sentence_types` task (S051.1) asks which of the four types a sentence is: declarative, interrogative, exclamatory, or imperative. It draws sentences from named **sentence type pools**. Each pool is a YAML file under `sentence_type_pools/` beside the root policy file, stored, named, loaded, and identified as a parts of speech pool is: the file name is a stable id, the pool's user-visible `name` is what tasks list, only pools a `sentence_types` task names are loaded, and two pools with the same name are a load error that names both files. A pool has `name`, `level_of_difficulty` (0.5 through 10, default 1), and `sentences`, which maps one or more of `declarative`, `interrogative`, `exclamatory`, and `imperative` to a list of sentences. A pool need not have all four types. Each sentence is written with its end mark, and is a string or a mapping with `sentence` and `level_of_difficulty`, which overrides the pool's.

```yaml
# sentence_type_pools/grade-3-mix.yaml
name: Grade 3 mix
level_of_difficulty: 1
sentences:
  declarative:
    - The bus is late today.
  interrogative:
    - Where did you put my mitten?
  exclamatory:
    - What a huge snowman that is!
  imperative:
    - Please close the door.
    - sentence: Watch out for the puck!
      level_of_difficulty: 1.5
```

The end mark must fit the type: a declarative sentence ends in `.`, an interrogative in `?`, an exclamatory in `!`, and an imperative in `.` or `!`. The quiz hides the end mark, so an exclamatory sentence should show its feeling in its words, such as "What a...", "How...", or "Wow,...". The same sentence may not be in a pool twice, under one type or two, whatever the case of its letters.

A task's `body` has `pools`, `timeout`, `correct_answers_required`, `minimum_questions`, and `maximum_questions`, which are the capitalisation task's as above, except that `timeout` defaults to `30s`. There is no filter by type and no `help_points`. A sentence's time is its level of difficulty times `timeout`, rounded up to whole seconds, so `level_of_difficulty: 1.5` with the default gets 45 seconds.

```yaml
tasks:
  sentence_types:
    sentence-types-1:
      group: younger
      body:
        pools: [Grade 3 mix]
        timeout: 30s
```

The load fails, and the previous policy stays in force, for two pools with the same name, a task that names an unknown pool, a pool with no sentences, a type other than the four, an empty sentence, the same sentence twice in one pool, a `level_of_difficulty` outside 0.5 through 10, or a sentence whose end mark does not fit its type. The error names the pool, and the type and sentence where there is one.

The run and its end conditions follow parts of speech tasks. The question asks "What type of sentence is this?" above the sentence in large text, without its end mark, and four large buttons: Declarative, Interrogative, Exclamatory, Imperative, always all four. Clicking a button is a try at once. There is no Submit button, and a key cannot choose a type. He has two tries, worth 1 and 0.5 points. After a wrong first try that button turns red and cannot be clicked again, and the page says "Not quite. Try again." A right answer shows the sentence with its end mark and the chosen button blue. After a wrong second try, or when the timer empties, the page shows the answer: the sentence with its end mark, the right button blue, and each type he chose red. "Next Question" and Enter are ignored for the first 3 seconds of the answer. The page is never sent a sentence's end mark or type until the sentence ends. The attempt `detail` is as for parts of speech, except that `settings` holds each sentence's `sentence`, `type`, and `level_of_difficulty`, a question holds its `type`, and each try holds the `choice` he made. A try the timer sent holds a `choice` of `null`.

The Help button, at the bottom right of the start, question, and answer screens, opens a help page that covers the quiz: its heading is "Sentence types help", and it shows all four types with their meaning, examples, and end mark rule, then two tips. Opening it costs nothing, and the timer keeps running. When the timer empties with help open, help stays open, and Back to the quiz then shows the answer. It is in the browser only, so a reload closes it and the timer is still running.

### Word problems tasks

A `word_problems` task draws problems from named **word problem pools**, on the maths quiz of the next section (`policy/word_problems.py`, `policy/word_problems_page.py`). Each pool is a YAML file under `word_problem_pools/` beside the root policy file, stored, named, loaded, and identified as a parts of speech pool is: the file name is a stable id, the pool's `name` is what tasks list, only pools a `word_problems` task names are loaded, and two pools with the same name are a load error that names both files. A pool has `name`, an optional `level_of_difficulty` (0.5 to 10), and `problems`. The body is `pools`, `timeout` (default `3m`; a problem's time is the pool or problem level times it), `correct_answers_required`, `minimum_questions`, and `maximum_questions`, with their defaults, ranges, and selection (uniformly, no repeats in a run) as in the other pooled tasks. All maths is LaTeX. In a YAML flow mapping (`{ ... }`) a LaTeX value that contains braces must be quoted.

A **word problem** has `text`, `variables` (the reference solution, letters to numbers), `equations`, `quantities`, and `steps`. A quantity has `name`, `value` (LaTeX in the variables), and optionally `unit`, `asked: true`, and `places` (answer to that many decimal places, otherwise exact). At least one quantity is asked. A quantity the problem does not ask for or need is a distractor. A **formula problem** has `text`, `formulas` (shown), `equation` (the relation the text describes), `known` (letters to numbers), `isolate`, `isolated` (`h = ...`), `answer` (`value`, which is the `isolate` letter, `places`, and `unit`), and `steps`. A step is `note` and optional `maths`, which may be a chain `a = b = c`.

```yaml
# word_problem_pools/grade-9.yaml
name: Grade 9 word problems
level_of_difficulty: 3
problems:
  - text: Eason has 16 coins made up of quarters and dimes. Zoe has twice as many dimes and 1/3 as many quarters. If they both have the same amount of money, how many coins does Zoe have?
    variables: { d: 10 }
    equations:
      - 10d + 25(16 - d) = 20d + 25\cdot\frac{16 - d}{3}
    quantities:
      - { name: "Eason's dimes", value: d }
      - { name: "Zoe's coins", value: '2d + \frac{16 - d}{3}', unit: coins, asked: true }
    steps:
      - { note: "Let d be Eason's dimes", maths: "10d + 25(16 - d) = 20d + 25\\cdot\\frac{16 - d}{3}" }
```

The load fails, naming the pool and the problem (`pool 'Name' problems entry 2: ...`), for two pools with the same name, no problems, maths that cannot be read, a word problem whose equations do not have exactly one solution or whose solution is not `variables` (the message gives the equations' solution), a quantity or step that uses a letter the problem does not have or does not work out to a single number, no asked quantity, two quantities with the same name, a formula problem whose `isolated` is not equal to what `equation` gives for the letter, and a step whose maths does not hold for the solution. The check is algebraic only (SymPy); it cannot tell whether a quantity or step matches the words.

A run stores the problems it started with (`problems` and `pools` in its settings), so editing a pool does not change a run. A question is stored whole on the attempt: `kind` (`word` or `formula`), `text`, `level`, `quantities` (`name`, `value`, `unit`, `asked`, `places`), `variables`, `equations`, `formulas`, `isolate`, `isolated`, `answer`, `answers` (the expected LaTeX of each asked quantity), `forms`, `shown`, and `steps` (`note`, `latex`). Each try's `answers` is what he sent: `{variables: [{letter, quantity}], equations, answers}` for a word problem (`quantity` is the position of the quantity in `quantities`), or `{isolated, answer}` for a formula problem. His equations are right when they use only his variables, have exactly one real solution, and that solution gives each variable the value of the quantity it stands for. A wrong try says "Your equations don't have exactly one solution.", "Your equations give the wrong value for <quantity>.", or "Your equations are right. Check your answer."; a formula problem says which of the expression and the answer is wrong. A try with a variable row left unfinished, a letter used but not defined, a repeated letter, no variable, no equation, or maths that cannot be read is refused and is not a try. Points, the timer, resume, and pass and fail are as in Maths tasks.

### Maths tasks

The grade 9 maths task types share one quiz, in `policy/maths_quiz.py` and `policy/maths_quiz_page.py`. A type adds only its own body fields and how it generates a question (`policy.maths_quiz.Kind`, registered in `policy/maths_kinds.py`). Its questions are generated when each is issued, from random numbers chosen so the answer is tidy, and are stored whole on the attempt with their answers and worked solution. The body's shared fields are `timeout`, `correct_answers_required` (default `min(7, maximum_questions)`), `minimum_questions` (default `correct_answers_required`), and `maximum_questions` (default 10, at most 50). Counts outside 1 to `maximum_questions` fail the load. The run, its pass and fail, and its timer are the parts of speech ones with `maximum_questions` in place of the runnable size, and no question repeats in an attempt.

The question screen shows the question as maths, a line saying what is asked and in what answer form, a reminder to work on paper, the toolbar of the maths sandbox, and one answer field (`x =`) with an Add solution button. Submit, or Enter in the last field, marks the whole set as one try, and an empty field is ignored. A try with no answer, or an answer that cannot be read, is refused and is not a try. A try is right when the set of answers holds every solution and no others, each in simplest form for the asked answer form (`policy/maths_marking.py`). A wrong try says one hint: "Not right yet.", "You have 1 correct solution, and there are more.", "1 of your solutions is correct and 1 is not.", or "Check your signs.". An answer with the right value in the wrong form says what to fix and uses a try, but never ends the question. Points are 1, 0.5, and 0.25 for a right answer on the first, second, and third or later try. A wrong value on the third try or later ends the question with 0 points. When a question ends with 0 points the page shows the correct answers and the worked solution, and after a right answer a Show solution button opens it. A question's `tries` hold the `answers` as typed, the `verdict` (`right`, `form`, or `wrong`) and the `hint`.

### Equations tasks

An `equations` task generates equations to solve from **patterns**, each a question shape with a fixed method of solution. `patterns` is a list of `pattern` names with an optional `weight` (a whole number, default 1), and `solutions` lists the kinds of answer the questions may have: `integer`, `fraction`, `root`, and `decimal` (to 2 places). Left out, every pattern that can give the task's solution kinds is used with weight 1, and `solutions` is `[integer, fraction]`. `timeout` defaults to `3m`, and each question's time is the timeout times its pattern's level.

| Pattern | Level | Solution kinds |
| --- | --- | --- |
| `one_step_add`, `one_step_multiply` | 0.5 | integer, fraction, decimal |
| `fraction_coefficient`, `two_step` | 0.75 | integer, fraction, decimal |
| `brackets`, `both_sides` | 1 | integer, fraction, decimal |
| `fractions`, `squares_cancel` | 1.5 | integer, fraction, decimal |
| `square`, `cube` | 1 | square: integer, fraction, root, decimal. cube: integer, root, decimal |
| `square_of_binomial` | 1.5 | integer, fraction, root, decimal |
| `isolate` | 2 | an expression in the other letters |

```yaml
tasks:
  equations:
    Linear equations:
      groups: [older]
      body:
        patterns:
          - { pattern: brackets, weight: 3 }
          - { pattern: fractions, weight: 2 }
          - { pattern: square_of_binomial, weight: 1 }
        solutions: [integer, fraction]
        correct_answers_required: 7
        maximum_questions: 10
```

The load fails, naming the task and the field, for an unknown pattern or solution kind, a weight that is not a positive whole number, a pattern listed twice, a listed pattern that cannot give any of the task's solution kinds (`cube` with `solutions: [fraction]`), or a count outside its range. A fraction answer is asked in `fraction` form, an integer or root in `exact` form, and a decimal in `decimal:2` form.

### Exponents tasks

An `exponents` task generates expressions to simplify with the exponent laws. `rules` is a list of `rule` names with an optional `weight` (a whole number, default 1), `bases` lists `numbers` and `letters` (default both), and `max_rules` (1 to 3, default 2) is the most laws one question combines. Each question uses between 1 and `max_rules` laws, the first drawn by weight and the others from the listed rules, and its time is the `timeout` (default `3m`) times 0.5, 1, or 1.5 for one, two, or three laws, counting a power of a power inside. Left out, `rules` is every rule with weight 1.

| Rule | Law |
| --- | --- |
| `product` | aᵐ · aⁿ = aᵐ⁺ⁿ |
| `quotient` | aᵐ / aⁿ = aᵐ⁻ⁿ |
| `power_of_power` | (aᵐ)ⁿ = aᵐⁿ |
| `power_of_product` | (ab)ᵐ = aᵐbᵐ |
| `power_of_quotient` | (a/b)ᵐ = aᵐ/bᵐ |
| `zero` | a⁰ = 1 |

```yaml
tasks:
  exponents:
    Exponent laws:
      groups: [older]
      body:
        rules:
          - { rule: product, weight: 2 }
          - { rule: quotient, weight: 2 }
          - { rule: power_of_product, weight: 1 }
        bases: [numbers, letters]
        max_rules: 2
```

Number bases are 2, 3, 5, 10, and -2, and letter bases are a, b, x, and y. A question uses one kind of base. Every exponent is a whole number from 0 to 20, with no negative exponents. The question is asked in `exponent` form with one answer field and no Add solution button. Powers of numbers stay powers (2⁷, not 128), and a coefficient that comes from multiplying coefficients is worked out (6a⁵b²). A power of a power is also used inside a power of a product or quotient when the base inside already has an exponent, and it counts toward `max_rules`: no question needs more laws in all than `max_rules`. When there is no room for it, the bases inside are raised from exponent 1, as in (x/3)³. A combination of rules that would always need more laws than `max_rules` is never asked. Under the default of 2, a power of a quotient is asked alone or with a power of a power or a zero exponent, because a product, quotient, or power of a product inside it always leaves a power to raise. The worked solution names every law it uses. The load fails, naming the task and the field, for an unknown rule or base, a weight that is not a positive whole number, a rule listed twice, or `max_rules` outside 1 to 3.

### Inequalities tasks

An `inequalities` task generates inequalities to solve, with the same body fields, defaults, timer, tries, and points as equations. `patterns` are `one_step` (level 0.5), `negative_coefficient`, `brackets`, `root` (level 1), and `compound` (level 1.5), each with an optional `weight`. `solutions` are `integer`, `fraction`, and `root` and describe the end points (`compound` gives integer and fraction, `one_step`, `negative_coefficient` and `brackets` the same, `root` all three). `answer_form` is `inequality`, `interval`, `both` (the default, two labelled fields that must both be right), or `mixed` (one of the first two, at random, for each question).

```yaml
tasks:
  inequalities:
    Inequalities:
      groups: [older]
      body:
        patterns: [brackets, negative_coefficient, compound]
        solutions: [integer, fraction]
        answer_form: mixed
```

The answer is read as bounds on the letter, so `-1 <= x` is `x >= -1` and `26/5 < x <= 18` is two bounds. A wrong try gets one hint for the first thing wrong: "Check the end point.", "Check which way the inequality points.", or "Check whether the end point is included.", and `[-1, ∞]` says "∞ always takes a round bracket." An answer in the wrong shape (an interval with no brackets, an interval in the inequality field) is refused and is not a try. The worked solution shows a sign reversal and ends with the answer in both forms. A question stores `ask` (what was asked), `variable` (its letter), `fields` (the labels of the answer fields), and `tools` (the extra toolbar buttons), and its `letter` is null because the fields have no `x =` label.

### Spelling tasks

A `spelling` task plays a recorded word, and he types it into a large box. The words are audio files the parent puts in directories under the household data directory. On the host that is `DAYWARDEN_DATA_DIR` in `.env`, `$HOME/daywarden` by default. It is mounted into the `decisions` container at `/var/lib/daywarden/data`, writable so that the parent portal's task page can move and retire words and write recordings made in the browser. Recordings waiting for the parent to keep them are in the hidden `.recordings` directory there, and are removed after a day. Spelling words being set up on the portal, with the setup's mode and directories, their sentence text, and the clips kept for them, are in the hidden `.weeks/<task name>` directory until the parent applies or cancels them. Everything the service moves or creates there keeps the host user as its owner. The `observations` container does not mount it, so it checks the spelling fields but not the recordings. `make up` creates it when it is missing. A plain `docker compose up` refuses to start without it rather than creating it owned by root. Every field is optional.

| Field | Default | Value |
| --- | --- | --- |
| `current_dir` | `spelling/current` | The words he is learning now, relative to the data directory. |
| `revision_dir` | `spelling/revision` | Older words for revision, relative to the data directory. |
| `alphabet_dir` | `spelling/alphabet` | Letter recordings for practice mode, relative to the data directory. |
| `attic_dir` | `spelling/attic` | Retired words, relative to the data directory. Never asked. It may be missing. The parent portal creates it the first time it retires a word. |

The four directory fields can also be chosen, and new directories made under `spelling/` and filled with words, from the task's page in the parent portal. See [Editing a task from the parent portal](#editing-a-task-from-the-parent-portal).
| `timeout` | `30s` | Typing time for each word, not counting audio. A duration as for arithmetic. |
| `maximum_replays` | 3 | "Repeat word" clicks allowed per word. 0 or more. |
| `maximum_sentence_plays` | 2 | "Use in a sentence" clicks allowed per word. 0 or more. |
| `current_required` | Every word in `current_dir` | Current words he must spell right. 0 up to the number of current words. |
| `revision_required` | 5, or every revision word when there are fewer | Revision words he must spell right. 0 up to the number of revision words. |
| `letter_pause` | `0ms` | Practice mode's pause between letters while spelling a word out. A duration, `0ms` or more. |
| `word_pause` | `300ms` | Practice mode's pause between the word and its spelling, both ways. A duration, `0ms` or more. |

Each word is one recording named `<word>.<ext>`, spoken clearly on its own, with an optional `<word>.sentence.<ext>` of a sentence that uses it. Audio is `.mp3`, `.wav`, `.ogg`, `.opus`, or `.m4a`, and the two files of a word may use different formats. The file name is the spelling: letters, `-`, and `'`, up to 22 characters. Homographs add a number, such as `read.1.opus` and `read.2.opus`, each with its own sentence clip. Both are spelled `read`. Names are matched without regard to case, and the word clip's casing is the one shown. Hidden files and other files, such as notes, are ignored. `bin/cut-clips` cuts one recording of a whole list into files named this way. See [Recording spelling clips](../README.md#recording-spelling-clips).

```yaml
tasks:
  spelling:
    weekly-spelling:
      group: younger
      pass_cooldown: 1
      body:
        timeout: 25s
        current_required: 8
        revision_required: 4
```

The alphabet directory holds one recording per character, named for it: `a.<ext>` to `z.<ext>`, `dash.<ext>` for `-`, and `apostrophe.<ext>` for `'`, matched without regard to case. Every letter is required. `dash` and `apostrophe` are required only when a word in either pool uses that character. Other files are ignored.

The load fails, naming the task and the field or the file, for an unknown field, a bare-number or zero `timeout`, a bare-number or negative `letter_pause` or `word_pause`, a directory path that is absolute or uses `..`, a directory the body names that does not exist, a badly formed audio file name, two word clips or two sentence clips for one word (`rope.opus` and `rope.mp3`), a sentence clip with no word clip, a word in more than one of the current, revision, and attic pools (`attic_dir: rope.opus is also in current_dir; a word belongs to one pool`), a target above its pool's size, no work at all (no current words and `revision_required` of 0), a missing alphabet directory, a character with no recording, or two recordings of one character (`a.opus` and `a.mp3`). A default word directory that does not exist is an empty pool. The attic is read with the same file-name rules as the other two pools, and words are compared by entry key, ignoring case, so `read.1` and `read.2` may be in different pools.

The directories are read when the policy loads and again whenever a run starts, so new recordings are used from the next run without a restart. Recording lengths are kept in memory and read again only for a new or changed file. A run keeps a copy of its words, targets, and queue on the attempt, so a file changed during a run does not disturb it. A word moved to the other pool or retired to the attic during a run still plays for the rest of that run, because a clip not found in the pool the run expected is looked for in the other pool and the attic. A run also keeps playing its words after the task's directories change, because the directories the run started with are searched before the task's new ones. His next run uses the new directories. A directory that goes bad after the load keeps the last list that read cleanly, and the service logs why.

A run asks every current word and `revision_required` revision words drawn at random, shuffled together. A right spelling, ignoring case and spaces at either end, scores for its own pool. A missed current word goes to the back of the queue while the current score is short of `current_required`. A missed revision word, while the revision score is short, is replaced at the back by a different revision word that is not right yet and not already waiting, or by the same word when there is no other. A word that will come back is not shown on screen. A word that will not come back is shown with the feedback. The attempt passes when every current word has been asked and both targets are met, so a target of 7 out of 10 still asks the last three words. There is no failure.

The word plays when the question appears. The box and the two buttons stay disabled, and the timer does not start, until it ends. Each "Repeat word" or "Use in a sentence" pauses the timer, keeps what he has typed, and disables the controls while the clip plays. A button turns grey once its limit is reached, and for the sentence when the word has none. The server allows the word clip, `timeout`, and half a second for the network, and adds a clip's length for each replay it accepts. Every play, the first included, also gets 1.5 seconds for the browser to fetch and start the clip, because the page's timer only runs after the clip has finished. It refuses a replay past the limit. An answer after that time is a timeout. When he passes or gives up, any words he missed in the attempt are listed in three columns until he presses "Continue" or Enter.

A small "Practice" button sits at the bottom right of the start and question screens. It asks "Start practice mode? Your current quiz progress will be reset." While it asks, the question's timer keeps running. "Yes, practice" closes any question showing as a timeout and starts a new run on the same attempt, so both scores go back to zero. Earlier answers stay on the attempt. Practice is always allowed, even for a task he has to finish. It never abandons the attempt, records a skip day, or passes the attempt. Practice walks every current word, plus each revision word he missed anywhere in the attempt, once each in random order. Each word is shown in large letters with "Practice: 3 of 12" at the top. The page plays the word, then spells it letter by letter, three times, saying the word before and after each spelling. `letter_pause` (no pause by default) separates the letters, and `word_pause` (300 ms by default) separates the word and its spelling, both before and after. A change to either takes effect from the next time he enters practice. "Next" stays grey until the sequence ends. Then "Say and spell the word until you know it." appears and "Next" turns blue and takes the focus, so Enter moves on. The last word's button says "Start quiz", which starts the new run's first question. A reload during practice returns to the start screen of the new run. "Try a different task" works as it does elsewhere.

Audio is served from `<task URL>/audio/<token>.<ext>` and `<token>.sentence.<ext>`, so the rule that lets the task page load lets the audio through. The token is 32 characters whatever the word, and only the server can read the word back from it. Letter clips are served from `<task URL>/audio/alphabet.<file>`.

The attempt `detail` holds `settings`, `runs`, `last_activity`, and `questions`. Each run also records `current_total`, `current_required`, `revision_required`, its `words`, and its `queue`. A run started by practice also records the words practised, in order, as `practice`. Each question has its `run`, entry `key` (such as `read.1`), the `word`, the `pool`, whether a `sentence` clip was available, `word_replays`, `sentence_plays`, his `answer`, the `outcome`, whether a missed word was `requeued`, `timeout_ms`, `allowed_ms` including audio, `received_ms` from issue, and the household-local `issued` time. Resume and expiry work as for arithmetic.

### Sound sets

Each outcome plays one sound, chosen at random from that outcome's directory in the policy image: `policy/static/sounds/correct/`, `incorrect/`, and `timeout/`. Every audio file in the directory is equally likely. Audio is `.mp3`, `.wav`, `.ogg`, `.opus`, or `.m4a`. Any other file, such as an attribution note, is never played. Adding or removing a sound is a file change in that directory. It takes effect when the policy image is rebuilt and the service restarts. A set with no audio plays nothing for that outcome, and the service logs a warning naming that set when it starts. The files are served at `/static/sounds/<set>/<file>` on the task host, which the proxy forwards without a decision like the task pages. A new sound stops the one before it. The page has no mute control.

## Rule sets

A rule set has a name, unique in the rule-set namespace, and an ordered list of rules. `entry` names the rule set where access decisions start. The name is required. If it is missing, or it does not name a rule set, the load fails.

Any rule set can be evaluated with no parent. The access path does that for `entry`. A quota does it for its own rule set, and then interprets the decision with the accrual table instead of the access rule below.

## Rules

A rule has a `condition`, the parameters of that condition, and two optional actions, `when_true` and `when_false`. An omitted action is `continue`.

Every rule returns one decision:

| Decision | Meaning |
| --- | --- |
| `continue` | Still unsure. If another rule follows in this set, evaluate it. If this was the last rule, the set's decision is continue. |
| `allow` | The request is allowed. Terminal. |
| `deny` | The request is refused, with a message. Terminal. The message is required. |
| `redirect` | The request is redirected. The location is an absolute `http` or `https` URL, or the token `revision_task`. Terminal. |
| `evaluate` | This rule's decision is the decision of the named rule set, or of the inline list. One of those, not both. |

`allow`, `deny`, and `redirect` are terminal wherever they are produced. A later rule does not run. A parent does not run. `evaluate` substitutes the child set's decision, including when that decision is continue. A child continue is acted on like any other continue: the next rule in the parent set runs, or the parent set itself returns continue when there is no next rule.

A continue that reaches a caller with no parent becomes a deny on the access path. The message is "No rule granted access." That applies to `entry` and to any other rule set evaluated as an access decision with no parent. A continue returned to a parent is not that case. The parent still has rules of its own, or itself returns continue to its parent.

A quota's evaluation is not an access decision. It uses the accrual table, so a continue stays a continue and accrues.

There is no `on_fallthrough`. A shared set that allows school and otherwise defers is a set whose false branch continues. The caller writes whatever should happen next after the `evaluate`. A caller that wants an allow when the shared set did not decide puts that allow on the following rule.

```yaml
allow_school:
  - condition: site_group
    group: school
    when_true: { action: allow }

# when_false is continue. The caller proceeds.
- condition: always
  when_true: { action: evaluate, ruleset: allow_school }
- condition: time_window
  window: younger_evening
  when_true: { action: evaluate, ruleset: younger_evening_sites }
```

If `allow_school` allows, the request is allowed. If it continues, `younger_evening` runs. If that continues as well and nothing follows, the set returns continue. At the top of the access path that continue is a deny.

An inline list has no name of its own. Logs identify it by the path of the rule that contains it. A named set is how a list is defined once and used in more than one place. A cycle in `evaluate` is a load error.

`revision_task` is replaced with a concrete absolute URL before the answer leaves the policy service. The scheme is always `https`. The host is the household `hostname`, or the hostname of the machine running Compose when that is left out. That name is read from the machine's `/etc/hostname`, not from the container's own hostname. The port is the household `port`, or the published policy port (`POLICY_PORT`) when that is left out. Port 443 is left off the URL. The URL is the task picker, `https://<hostname>:<port>/tasks/next`, which opens an available task for the client group, or says there is nothing to revise. The addon sees only `allow`, `deny`, or `redirect`.

The policy service has no special handling for its own pages. The proxy forwards every request for a name in `PARENT_NAMES`, other than `localhost`, `127.0.0.1`, and `::1`, without asking for a decision, the same as a host in `config/bypass.txt`, and adds the child's address as `X-Daywarden-Client`, so the task pages know which child is asking. That holds at any time, including at bedtime, and while the policy service is down. The proxy reads `PARENT_NAMES` when it starts, so list the same names in `bypass.txt`, which it reads on every request. `dw check` warns about a name in `PARENT_NAMES` that `bypass.txt` does not match. A name the browser uses for the policy server that is in neither list is judged by the rules like any other URL, and a redirect to `revision_task` then loops. That name is missing from the certificate too, so add it to both. The policy file does not set a `revision_task` URL. A file that still sets one fails to load. Rules still redirect to the token `revision_task`.

### Back to the page he was sent away from

The proxy sends the request's `Sec-Fetch-Dest` and `Accept` headers with each decision request, as `sec_fetch_dest` and `accept`, when the browser sent them. The decision log records them with the rest of the request.

A request is remembered for its source address when all of these hold:

- The rule that decided it redirected to `revision_task`. A redirect to an absolute URL written in the policy file, an allow, and a deny are not remembered and do not change what is remembered.
- The method is `GET`.
- It is a page load. `Sec-Fetch-Dest: document` is a page load, and any other `Sec-Fetch-Dest`, such as `image`, `script`, `empty`, or `iframe`, is not. A request with no `Sec-Fetch-Dest` is a page load when its `Accept` header includes `text/html`. Browsers leave `Sec-Fetch-Dest` off plain `http` requests, so those are judged by `Accept`.
- The URL is not on the policy server, so the task pages and `/tasks/next` are never remembered, even when one task page is redirected to another.

The address is normalized the way client groups are matched, and each address keeps one URL: a later remembered request replaces it. The client group does not matter, so two computers in one group, or a computer in the `default` group, each have their own. The URL, the household day it was remembered on, and the time are stored in the policy database (`return_pages`), so a restart does not lose them. Hosts on the proxy bypass list never reach the policy service, so they are never remembered.

When an attempt passes on a quiz page, the service takes the URL remembered for the address the task page sees, which is `X-Daywarden-Client` when the proxy forwarded the page. A URL remembered on an earlier household day is not used. It decides that URL for that address with the same rules the proxy would use at that moment. An allow is sent back with the pass, and the "Well done" screen shows "Going back to <host>", a "Go now" button, and "Next task" when another task is available. The page opens the URL in the same tab after 5 seconds, or at once on "Go now" or Enter. "Next task" stops the countdown. When the URL would be redirected or denied, or nothing is remembered, "Well done" is unchanged. On a spelling pass with missed words, the countdown starts when "Continue" brings up "Well done". A failure, a give-up, and a `parent_check` pass forward nothing, and they leave the URL in place.

The return is an ordinary request through the proxy, decided like any other. When the proxy allows exactly the remembered URL for that address, by the forward or because he opened it himself, the URL is forgotten. Opening it from "Well done" again needs a new redirect.

### Conditions

| Condition | Parameters | True when |
| --- | --- | --- |
| `time_window` | `windows`: one or more time-window names | The request time falls inside any named window. |
| `site_group` | `groups`: one or more site-group names | The request's site group is one of those names. |
| `client_group` | `groups`: one or more client-group names | The request's client group is one of those names. |
| `tasks_required` | `required`: a whole number, zero or more | The classified client group's passes for the local date are at least `required`. The `default` client group has its own count. |
| `time_remaining` | `quota`: a quota name | That client group's ended time on the quota is strictly under the quota's time limit. A limit of zero is never under. |
| `volume_remaining` | `quota`: a quota name | That client group's stored bytes on the quota are strictly under the quota's byte limit. A limit of zero is never under. |
| `always` | none | Always. |

`group` is accepted where `groups` is stored, and `window` where `windows` is stored. Each is the convenience for a single name. The model stores a list. Specifying both the singular and the plural is a load error. An empty list is a load error.

`tasks_required` compares today's score, described under [Today's score](#todays-score), with `required`. The score is read from the attempt rows for this client group whose outcome is `pass` and whose finish falls on the household day. The count resets at local midnight. Another client group's passes do not count. Failure and giving up do not increment it. A required count of zero is true for every client group, including `default`.

There is no per-weekday count. A different count on a different day is a different rule under a different window. Per-weekday targets inside a spelling task stay on that task.

A parameter that belongs to another condition is a load error. An unknown condition is a load error. An unknown name is a load error.

On an `always` rule the false action is never used. Leave it out and it defaults to continue.

## Proxy configuration

`proxy_configuration` is optional, and may be in any file of the configuration, once. It decides which hosts the proxy auto-configuration file sends direct, so a browser opens them without the proxy:

```yaml
proxy_configuration:
  direct:
    local_subnets: false
    local_domains: false
    extra: ["*.home.arpa", 10.8.0.0/16]
```

`direct` holds five switches, `localhost`, `plain_host_names`, `policy_server`, `local_subnets`, and `local_domains`, each `true` or `false`, and an `extra` list. A switch left out is on, and the whole section left out means every switch on and no `extra`. Each `extra` item is a host name, a host glob with `*` and `?` as in `config/bypass.txt`, a domain written with a leading dot that also covers every name under it, an IPv4 or IPv6 address, or a subnet in CIDR form. An unknown key, a switch that is not `true` or `false`, and an item that is none of those forms, such as `10.8.0.0/33` or `http://nas/`, are load errors, listed with the rest. What each switch covers is in [docs/child-computer.md](child-computer.md#proxy). The decisions never see a direct host, so no rule applies to it.

## Decision log

A decision log line names the client group and the site group, each of which may be `default`, and names the rule set and rule index that produced the decision. Inline sets use their path. The line also carries the allow, deny, or redirect that was returned to the addon. When a top-level continue became a deny, the line says that.

# Illustration

This sketch is the shape, not a proposed household policy. The younger client group gets reading before school and reading plus YouTube in the evening. The older client group has a longer weekend span and a larger quota. An address in neither group is the client group `default`. Nothing in `household` grants access to `default`, so those requests fall off the end and are denied. Sites that match no configured pattern are the site group `default`, and the same fall-through denies them unless some rule that did run allows every site.

```yaml
entry: household
timezone: America/Toronto
# The name external clients use to open the policy server.
hostname: policy.home
# Set port when a reverse proxy changes the port. The default is the published policy port.
bucket_length: 5m
# How long the usage graph's drill-down to hosts is kept, in whole days. The default is 30d.
host_retention: 30d
# How long each request row is kept, in whole days. The default is 30d.
request_retention: 30d
time_grace: 5m
volume_grace: 1M

client_groups:
  younger:
    addresses: ["younger.lan"]
  older:
    addresses: ["older.lan", "older-tablet.lan"]

site_groups:
  school:
    priority: 10
    patterns:
      - classroom.google.com
      - docs.google.com
  reading:
    priority: 20
    patterns:
      - "*.wikipedia.org"
      - "*.wikimedia.org"
  entertainment:
    priority: 30
    patterns:
      - "*.youtube.com"
      - youtube.com
      - youtu.be

time_windows:
  younger_before_school:
    periods:
      - start: "07:00"
        end: "08:30"
        days: monday-friday
  younger_evening:
    periods:
      - start: "15:00"
        end: "18:00"
        days: monday-thursday
      - start: "12:00"
        end: "18:00"
        days: friday-sunday
  older_weekend:
    periods:
      - start: "14:00"
        end: "18:00+2"
        day: friday
  weekday_bedtime:
    periods:
      - start: "20:00"
        end: "07:00"
        days: monday-thursday

quotas:
  younger_entertainment:
    time: 30m
    ruleset: entertainment_meter
  older_entertainment:
    time: 2h
    ruleset: entertainment_meter

rule_sets:
  household:
    - condition: client_group
      group: younger
      when_true: { action: evaluate, ruleset: younger }
    - condition: client_group
      group: older
      when_true: { action: evaluate, ruleset: older }

  entertainment_meter:
    - condition: site_group
      group: entertainment
      when_true: { action: continue }
      when_false: { action: deny, message: "Not entertainment." }

  allow_school:
    - condition: site_group
      group: school
      when_true: { action: allow }

  younger:
    - condition: always
      when_true: { action: evaluate, ruleset: allow_school }
    - condition: time_window
      window: younger_before_school
      when_true: { action: evaluate, ruleset: younger_reading }
    - condition: time_window
      window: younger_evening
      when_true: { action: evaluate, ruleset: younger_evening_sites }
    - condition: always
      when_true: { action: deny, message: "It's bedtime." }

  younger_reading:
    - condition: site_group
      group: reading
      when_true: { action: allow }
      when_false: { action: deny, message: "That site is closed before school." }

  younger_evening_sites:
    - condition: site_group
      group: reading
      when_true: { action: allow }
    - condition: site_group
      group: entertainment
      when_true: { action: evaluate, ruleset: younger_youtube }
    - condition: always
      when_true: { action: deny, message: "That site is closed this evening." }

  younger_youtube:
    - condition: tasks_required
      required: 1
      when_false: { action: redirect, location: revision_task }
    - condition: time_remaining
      quota: younger_entertainment
      when_true: { action: allow }
      when_false: { action: deny, message: "Time is up for today." }

  older:
    - condition: always
      when_true: { action: evaluate, ruleset: allow_school }
    - condition: time_window
      window: older_weekend
      when_true: { action: evaluate, ruleset: older_weekend_sites }
    - condition: always
      when_true: { action: deny, message: "It's bedtime." }

  older_weekend_sites:
    - condition: site_group
      groups: [reading, entertainment]
      when_false: { action: deny, message: "That site is closed this weekend." }
    - condition: site_group
      group: reading
      when_true: { action: allow }
    - condition: tasks_required
      required: 2
      when_false: { action: redirect, location: revision_task }
    - condition: time_remaining
      quota: older_entertainment
      when_true: { action: allow }
      when_false: { action: deny, message: "Time is up for today." }
```

`entertainment_meter` denies on a false site-group test so the shared quota does not accrue every forwarded request. The deny message is unused on the accrual path. It is there because an explicit deny requires a message, including when the same set is later evaluated for access.

`younger_youtube` omits `when_true` on the task rule. That defaults to continue, so a passed test falls through to the time check. The quota sets no byte limit, so a `volume_remaining` check against it would always fail. The illustration does not make that check. `older` and `younger` share `allow_school`. School returns allow and stops. Anything else returns continue, and the caller's next rule runs.

The Monday-to-Thursday entertainment schedule from the problem statement is the same nest: a bedtime deny, a school-hours redirect, an outside-the-evening deny, then tasks, then quota. A Friday-to-Sunday span can be the `+2` period instead of three copied rules.

# Files

YAML is the authoring format. Named rule sets are the reuse mechanism. The loader rejects YAML anchors and aliases.

Clock times are quoted, as in the illustration. Household keys and entity definitions may appear in any file, including a file brought in by `include`. Each one appears once in the whole configuration. A second `bucket_length`, a second `entry`, or a second definition of the same name is a load error. The loader does not let a later file override an earlier one. Duplicate keys inside one file are the same error. The parser must notice them. A YAML loader that quietly keeps the last copy is not acceptable here.

`entry` is required somewhere in that configuration. A configuration that never sets it fails to load.

A file may name other files or directories:

```yaml
include:
  - clients.yaml
  - sites.yaml
  - children
```

Paths are relative to the file that contains the `include`. A directory include loads the `*.yaml` and `*.yml` files in that directory, in lexicographic order, and does not walk into subdirectories. A subdirectory is included by a path or by an `include` in one of those files. The loader remembers each file by its canonical path. A file that is already loaded is skipped, including when the includes form a cycle. That is the same idea as an include guard. It is not an error. A cycle in `evaluate` is a different thing and is still a load error, because a rule cycle does not terminate.

The load is atomic. Every file is parsed, the namespaces are merged, and references are checked. Any error rejects the whole load and leaves the policy already loaded in force. A missing root file also keeps the policy already loaded. At start there is none, so nothing is allowed until the file is there. A missing included path, when the root file is present, is an error. The root file's name must end in `.yaml` or `.yml`. Any other name is a load error that names the file, whether or not it exists.

A load that fails lists every error it can find, not only the first, so every mistake can be fixed in one pass. Every file is read. Each top-level setting, client group, site group, time window and each of its periods, quota, rule set and each of its rules, and task is checked on its own, and a mistake in one does not hide a mistake in another. Within a period or a task, each field is checked on its own too, so a bad start clock and a bad weekday, or a bad `timeout` and a bad question count, are both listed. An item with an error still counts as defined, so a rule that names it does not get a second "unknown" error. Every instance of a whole-policy problem is listed: each pair of site groups that share a priority, each address in two client groups, each `evaluate` cycle, and a missing `entry` beside the rest. A YAML syntax error stops only the file it is in. Includes named only in that file cannot be found, so they are not read. Each error appears once, starts with its file and line, such as `config/policy.yaml:42:5:`, and the errors are sorted by file, in the order the policy includes them, then by line. A DNS name that does not resolve is a warning, listed after the errors. It is not an error.

## Applying an edit

`dw reload` applies an edit to the running decisions, observations, and autoconfig services, without restarting a container. It checks the policy first, with the same code the services run, and changes nothing while there is an error. A good policy is used for the next request through the proxy, and the next fetch of the proxy auto-configuration file. That covers every setting in the policy files: time windows, rules, site group patterns, client group addresses, quotas, tasks, `hostname`, `timezone`, `bucket_length`, `host_retention`, `request_retention`, and `proxy_configuration`. A reload keeps:

- **Attempts in progress.** A quiz run keeps the questions, words, deadlines, and tries it started with, and it is scored and recorded as it would be after `dw down` and `dw up` with the same edit. The next attempt that starts uses the new task settings. A task the edit adds can be started, and one it removes is no longer offered.
- **Transfers already running.** A download or video keeps the deadline and byte ceiling recorded when it was allowed. A reload does not make it walk the rules early. When it reaches them, it is walked again with the reloaded policy, using the client group and site group from its approval.
- **Sessions.** A parent signed in to the parent pages stays signed in.
- **Usage.** Usage recorded before the reload counts against the reloaded limits. A new `bucket_length` closes the buckets open at the moment of the reload, as a restart with the new length would.

A DNS name that does not resolve keeps the addresses it had before the reload. A missing `policy.yaml` is refused, as any other error is. `dw check` runs the same check and changes nothing. `dw up`, `dw restart`, and the start at boot run it before they start anything, so a broken policy cannot start daywarden into a crash loop.

`config/bypass.txt` is read by the proxy on every request, and spelling recordings when a quiz run starts, so neither needs a reload or a restart. A change to `.env` or `docker-compose.yml`, and a newly installed version, change the containers themselves, and they need `dw restart`. `dw reload` names the services still running with the old settings. A change to `PARENT_NAMES` is one of those, and the proxy is among the services named.

Apply policy changes and upgrades overnight, while the child is not using the computer. A reload never changes the set of an attempt already stored, but it can make a task required partway through the day, and a potential pass he has already made then waits on that task. For example, he has passed spelling as a potential task, and a reload makes spelling and two new tasks required. Spelling was passed today, so it is not required, but its point waits until both new tasks are passed: three tasks where two would have done. A parent check makes up for it. An upgrade restarts the services, so a quiz on the screen reloads.

# Usage graph

The parent portal's usage graph reads both ledgers. With no quota in play it counts the site-group rows, so traffic that no quota accepts is included. With a quota chosen, or grouped by quota, it counts the quota rows. A quota row keeps its client group but not its site group, so site groups and quotas are never used together. [S030.1](../stories/S030.1-usage-graph.md) describes the graph.

Each observation is also filed under its host, beside the site group and beside each quota, with its bytes down and up apart. The host is the host name of the URL, with the port only when it is not the scheme's default. A host gains a bucket's length once, however many requests it served in that bucket. These rows are what a drill-down from a line on the graph reads, as [S030.2](../stories/S030.2-usage-by-host.md) describes. They are much larger than the others, so they are kept for `host_retention`, a whole number of days, 30 when it is left out. Each judged request is also one row keyed by the proxy's flow id, updated as reports arrive, which the request table and [S030.3](../stories/S030.3-request-table.md) read. Those rows are kept for `request_retention`, with the same form and default as `host_retention`. The observations service deletes older host and request rows when it starts, after each reload, and every hour. The site-group and quota rows, and so the graph, are kept for good.

## Fetch metadata and the Fetch filter

A single page load can spawn dozens of images, scripts, stylesheets, frames, ads, and scripted fetches, so a request table is mostly those. Browsers say what each request is for in Fetch Metadata request headers, and each request row keeps five of them, as the browser sent them, in the columns after Method. A header the browser did not send is a blank cell. Browsers send them only to `https` and other trustworthy addresses, so a plain `http` page, a tool such as `curl`, and every request from before [S030.4](../stories/S030.4-request-fetch-metadata.md) have all five blank.

| Column | Header | Common values |
| --- | --- | --- |
| Dest | `Sec-Fetch-Dest` | `document` for a page in the tab, `iframe` for a page inside a page, `image`, `script`, `style`, `font`, `video`, `audio`, and `empty` for a script's own fetch. |
| Mode | `Sec-Fetch-Mode` | `navigate` for opening a page, `no-cors` for most images and scripts, `cors` and `same-origin` for a script's fetches, and `websocket`. |
| Site | `Sec-Fetch-Site` | `none` when the child typed the address or used a bookmark, `same-origin` and `same-site` for the same site, and `cross-site` for another. |
| User | `Sec-Fetch-User` | `?1` when the child's own click, key, or typing opened the page. Never sent for anything else. |
| Purpose | `Sec-Purpose` | `prefetch`, or `prefetch;prerender`, when the browser loads a page ahead in case the child opens it. |

The Fetch pull-down on the Requests page, and above the table in a host drill-down, chooses one of three levels:

- **All requests** lists every request.
- **Documents (Sec-Fetch-Dest: document)** lists requests whose Dest is `document`, except those loaded ahead with a Purpose naming `prefetch`, and requests with no Dest that are a `GET` whose `Accept` includes `text/html`, which is how a plain `http` page load looks. Frames, images, scripts, stylesheets, fonts, and script fetches are left out. A refused request follows the same rule as an allowed one.
- **User-activated documents (Sec-Fetch-User: ?1)** lists Documents that the child's own action opened. A page a script or a meta refresh moved to on its own is left out, and so is every plain `http` page, which carries no User.

At either documents level, Hide redirect hops leaves out allowed requests whose site answered with a 3xx redirect, such as `www.google.com/url` when a search result is clicked, so the page it lands on is listed alone. A request the policy redirected is still listed. The level and the checkbox are in the page address, but not in a preset.

The documents levels make the list much likelier to be the pages the child opened. It is not an exact address-bar history:

- A single-page site such as YouTube, TikTok, or Reddit changes the address with scripted fetches after the first page load, so only the first page of such a visit is listed.
- A page a service worker answers from its cache never reaches the proxy.
- Chrome may prerender a page while the child types in the address bar. When the child then opens it, the prerender is the only request, and it is left out.
- Requests from before S030.4 have no Fetch Metadata and no record of their `Accept`, so they are listed only under All requests.

`default` is a real slice for both kinds of group. Traffic that matched no configured group is visible there. An observation still answers success when the policy service is only recording it. Metering does not turn into a refusal.

# Other fixed rules

- The decision API is `allow`, `deny` with `403` and a message, or `redirect` with `302` and an absolute URL.
- Glob matching, as listed under site groups.
- The household timezone, local midnight, and DNS resolution at load time.
- Start-inclusive, end-exclusive periods, including the one-midnight rule for an end clock that is earlier than the start.
- One point per task per day, for the classified client group and the local date, as described under [Today's score](#todays-score).
- Bucket length, ended buckets for time, stored bytes for volume, and no banking across midnight. Byte suffixes are `b`, `k`, `M`, `G`, and `T`.
- A policy file that fails to load does not replace the policy already loaded.
- Unknown keys are rejected.

# Later, and not required for the rule engine

- **Cutting a live transfer** is [S008.6](../stories/S008.6-cut-transfer.md). The thresholds are above. The addon stops the flow when the observation response is `{"action":"cut"}`. Any failure to get that response leaves the transfer alone. A household day that starts at a clock other than midnight is [S009](../stories/S009-household-day-boundary.md), and it is not part of the cut. This is not required for the rule engine.
- **Applying a policy edit to a transfer already in flight.** The cut re-walks when a recorded deadline or ceiling is reached, and it keeps the groups from the approval. A flag that makes every live transfer walk again on its next observation, including a fresh classification, is not built.
- **A shared quota pool** across client groups. Balances stay per client group.
- **Any scoring other than the score described under [Today's score](#todays-score).**
- **A proxy configuration URL** that tells the browser not to send the policy server's requests to the proxy at all. That is [S019](../stories/S019-proxy-configuration-url.md). Until then, `config/bypass.txt` and the proxy's `PARENT_NAMES` bypass let them through.

# Where the work lives

[S008](../stories/done/S008-hierarchical-policy.md) built the policy loader, the rule engine, the usage ledger, the usage report, and the household sample. [S008.6](../stories/S008.6-cut-transfer.md) is the live-transfer cut. It is not required for the rule engine.

[S003](../stories/S003-revision-tasks.md) assigns tasks to a client group and feeds `tasks_required`. [S007.2](../stories/S007.2-edit-policy.md) edits these entities and rule sets. [S007.3](../stories/S007.3-edit-tasks.md) assigns tasks to a client group.