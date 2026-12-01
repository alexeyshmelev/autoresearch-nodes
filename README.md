# Autoresearch Nodes

Autoresearch Nodes is a local dashboard for following research carried out with an
AI agent. It turns a project into a connected map of the important steps, so you
can see what the agent is investigating, how an experiment was run, and what
the results mean.

A card represents a meaningful part of the work, such as a dataset, an idea, an
experiment, a result, or a running component. Arrows explain how those parts
relate. Open a card to inspect its evidence, plots and files, ask a question, or
leave guidance for the agent.

![A toy research workflow shown as connected cards](docs/screenshots/research-workflow.png)

*An illustrative workflow with simulated results. The screenshots show an
earlier interface preview.*

## How it works

1. **Start with a question.** Give your agent a research problem and the
   evidence or project folder it should use.
2. **Follow the work.** The agent publishes structured updates to the local
   server. The dashboard arranges the cards and displays their connections.
3. **Explore and steer.** Read the cards in order, open figures and files, and
   respond to questions or leave comments. The agent can use that feedback to
   improve its work.
4. **Keep the evidence.** Project records are stored in SQLite, with files and
   experiment artifacts kept in the project workspace.

The dashboard is a shared view and record. An agent still needs to perform the
research and publish accurate updates. Bundled skills provide reusable
instructions for research, scientific writing, figures, and other specialist
tasks.

![The research skill library](docs/screenshots/skills-library.png)

## Try the demos

You need Python 3.9 or newer. From this folder, run:

```sh
python3 -B autoresearch.py start --demo
```

Open the local URL printed by the command. Use the workspace menu to explore the
research, competition, and application examples. The digits example includes
measured results and plots. A labeled replay demonstrates changing execution
states. The first screenshot above is a separate simulated illustration.

To stop the local server:

```sh
python3 -B autoresearch.py stop
```

## Use it with a project

From this repository, initialize a local dashboard for an existing project:

```sh
python3 -B autoresearch.py init /absolute/path/to/your/project --kind research
```

Choose `research`, `competition`, or `application` for the project kind.
Initialization creates a local `.autoresearch` directory in that project and
returns a dashboard URL. Point your agent to the copied `AGENTS.md` and
`skills/autoresearch/SKILL.md` inside that directory.

The agent first inspects existing evidence and builds the graph. Automatic
codebase optimization is disabled by default and can be enabled in the
workspace settings after the initial graph is ready. Explicit requests to change
code or run experiments have their own scope.

To update an existing project instance, run the same `init` command from the
updated master. The upgrade preserves its graph and project data and checks for
local framework changes before replacing files.

## Agent interface

The browser and agent use the same local server. Run
`python3 -B autoresearch.py --help` for the command-line interface, or open
`/api/contract` on the local server for supported actions and fields. Agents
publish card content, evidence, status and relationships through this
structured interface. The dashboard manages layout and grouping.

Read [AGENTS.md](AGENTS.md) for the workspace workflow and
[the skill library](skills/autoresearch/SKILL.md) for research guidance. The
dashboard also provides a searchable Skills library. Third-party skill licenses
and source information are in [the notices](skills/THIRD_PARTY_NOTICES.md).

## Project layout

- `autoresearch.py` starts the local server and initializes project instances.
- `app/` contains the Python server, storage and agent interface.
- `web/` contains the dashboard and bundled demo evidence.
- `skills/` contains the research and specialist instructions.
- `tests/` contains the project's automated checks.

Project workspaces and runtime state are local. The repository excludes
`local/`, project `.autoresearch` directories, and exploratory work.
