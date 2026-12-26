# Problems people report with AI factories

We read what users of other spec-driven tools complain about, in their issue trackers, and checked Pavedline against it.
Some of these we had too. Read on 2026-12-26; some of the issues are closed, so those tools may have
improved since.

| People report | Where | Pavedline |
|---|---|---|
| Existing specs are hard to change once work started | [spec-kit #1191](https://github.com/github/spec-kit/issues/1191) | **Solved.** A change is a small intent file that updates the spec, and only slices not yet merged are planned again |
| No path for fixes after the first build | [spec-kit #442](https://github.com/github/spec-kit/issues/442) | **Solved.** A bug fix or a text change skips steps 1 to 8 and goes straight to build |
| Too many questions | [superpowers #2530](https://github.com/obra/superpowers/issues/2530) | **Better.** Choose "Only what matters" and the rest comes as one list of recommended answers |
| It is slow and does too much for small work | [superpowers #743](https://github.com/obra/superpowers/issues/743) | **Partly.** Small changes take the light path. The first eight steps are still real work before the first feature |
| Plans say too much too early | [superpowers #895](https://github.com/obra/superpowers/issues/895) | **Better.** Only the next wave is planned, with at most 6 slices |
| Sessions grow until the AI forgets | a common complaint | **We had this.** Since v0.2.1 each session does one piece of work, then clears |
| Work that never quite finishes | a common complaint | **We had this.** Since v0.2.1 every piece ends in one of three ways, and what is left is a numbered list |
| It cannot take over an existing codebase | [spec-kit #264](https://github.com/github/spec-kit/issues/264), [BMAD #92](https://github.com/bmad-code-org/BMAD-METHOD/issues/92) | **Not solved.** `/pavedline:upgrade` brings an older Pavedline project up to date. It does not adopt other apps |
| The AI approves its own work | a common complaint | **Solved.** The writer never reviews. A second agent sees only the code, and on risky changes a third tries to break it |

What nobody has shown yet, us included: a product taken all the way to a live cloud this way, in public.
