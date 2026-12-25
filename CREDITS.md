# Credits

Before writing this kit I read how other people set up their environments for
building with AI. No code was copied from any of these projects. What I took are
ideas, and this is where each one came from.

## Skills and plugins

- [agentskills/agentskills](https://github.com/agentskills/agentskills) (Apache-2.0). The format every skill here follows: a folder, a `SKILL.md`, a name and a description that says when to use it.
- [Claude Code documentation](https://code.claude.com/docs/en/plugin-marketplaces) and [anthropics/claude-code](https://github.com/anthropics/claude-code). The plugin, marketplace, hook and subagent formats.
- [obra/superpowers](https://github.com/obra/superpowers) (MIT). The rule that nobody says "it works" without having run it in that session, which is in `AGENTS.md` and in the `checkpoint` skill. Also the idea of a session-start hook that gives the assistant its bearings.
- [OthmanAdi/planning-with-files](https://github.com/OthmanAdi/planning-with-files) (MIT). Keeping the plan and the progress in files inside the project, so a new session can pick up where the last one stopped. Here that is `BRIEF.md`, `DEMO.md` and `.lab/state.json`.

## Events

- [navin-oss/hackathon-project-factory](https://github.com/navin-oss/hackathon-project-factory) (MIT). Reviewing your own project the way the jury will, and ranking the fixes by points gained for the time they take. That became the `judge` skill and agent.
- [MLH hackathon rules](https://guide.mlh.io/general-information/judging-and-submissions/rules-for-your-hackathon), the [AI Tinkerers handbook](https://nashville.aitinkerers.org/hackathons/h_qDGO8VLY8QE/handbook) and the [TechCrunch Disrupt rules](https://techcrunch.com/events/disrupt-europe-berlin-hackathon/disrupt-europe-hackathon-rules). They disagree about code written before the event, which is why `lab disclose` and `--from-scratch` exist.
- [JetBrains, notes from the judging table](https://blog.jetbrains.com/ai/2026/06/how-to-win-a-hackathon-notes-from-the-judging-table/). The weight the first thirty seconds of a pitch carry, and a working demo over an ambitious one.

## Security and evaluation

- [NVIDIA/garak](https://github.com/NVIDIA/garak) (Apache-2.0) and [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) (MIT). Their lists of probes showed me which families of prompt injection a small test should cover: hidden characters, fake system messages, closed tags, split secrets, requests to call a tool. `lab attack` has one example of each. For a real audit, use those tools.

## Libraries

- [uv](https://github.com/astral-sh/uv) (MIT or Apache-2.0) installs the kit and every project made with it.
- [anthropic-sdk-python](https://github.com/anthropics/anthropic-sdk-python) (MIT) is the optional extra for Claude.
- [microsoft/markitdown](https://github.com/microsoft/markitdown) (MIT) is the optional extra that reads PDF and Office files.
- [scikit-learn](https://github.com/scikit-learn/scikit-learn) and [pandas](https://github.com/pandas-dev/pandas) (both BSD-3-Clause) are used by the baseline script in the `build-baseline` skill.
