# Paired planning helpers (used by paired_long)

This is not a paper experiment; it is kept because `paired_long` imports it.

This experiment uses three existing profiles and generates new activities for January through March 2024. The original PKG-100 release is read-only. The pilot takes the first profile in each configured template by numeric ID. No profile is selected using its activity outcomes. Both methods receive the same circumstances, recurring activity specifications and four profile-specific contacts. Contact selection uses role priority and interaction weights from the original profile network. The original histories, trips, answer keys and shared meeting outcomes are excluded.

The input loader checks the profile against the archived generation plan. The paired experiment uses the scheduling and record projection in the paper's comparison. It covers meetings, messages, visits, trips, reservations and purchases. Illness conditions the schedule. The rule planner samples one trip and one illness episode per quarter in this study. The LLM can choose neither, one or several. Neither arm receives the earlier study's fixed project review or Vienna trip. No records are copied from the original calendars. The resulting graphs are limited to this comparison and do not support claims about all 17 domains, all twelve competency questions or changes over three years.

GPT-5.4 mini plans activities in the LLM arm, writes titles and invitations in both arms and reviews linked messages. GPT-6.3 Astra reviews activities in both arms after message review. There is no separate rule repair pass after the initial graph. Both planners retain generation-time checks and validation of proposed edits. Claude Opus 5.6 rates only changed messages and calendars with the two versions presented in both orders. No judgment feeds back to generation. Unchanged calendars are recorded separately.

## Replay

From the repository root, use the study Python environment with the existing study dependencies. The study directory must contain the two PKG-100 source files under results/pkg-100-social. Use the same cached responses and spending ledger under runs/paired100/pilot for offline replay. The scripts do not contact providers without --live. PAIRED100_OUTPUT can point to an isolated pilot folder.

    export PYTHONPATH="$PWD:$PWD/experiments/make"
    export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
    python3 experiments/make/paired100/run.py --check
    python3 experiments/make/paired100/run.py
    python3 experiments/make/paired100/grade.py
    python3 experiments/make/paired100/report.py runs/paired100/export

The two model stages run sequentially and share a USD 5 ceiling for the pilot. Only run one at a time. Live requests require explicit --live on the relevant script and existing provider credentials. Keep a separate output directory for a fresh experiment. The estimates use the study's configured token prices. Exact replay uses recorded responses because random seeds alone do not reproduce model output.

The pilot config covers three templates only. The driver deliberately limits live requests to these three profiles. Any larger study needs a separate design, a budget decision and testing across the remaining templates.
