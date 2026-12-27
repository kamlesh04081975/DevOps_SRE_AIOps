# Reading the dashboard

Each issue is one row. The eight squares are the eight stages.

| Square | Meaning |
|---|---|
| Green tick | Stage done |
| Amber dots | On hold, one approval needed |
| Red flag | People must decide or investigate |
| Solid red cross | The stage failed and the workflow stopped safely |
| Dash | Not needed |
| Dashed outline | Not reached |

The last column says what is happening, the stage number and who must act. Select an issue to see the evidence, the reason for its level, the past case it matched, approvals and full history.

## The figures

| Figure | How it is counted |
|---|---|
| Fixed with no human | Level 1 issues closed, out of all issues fixed |
| Human steps | Each approval, rejection, lesson approval or fix by hand |
| Error budget used | Error rate x minutes, divided by the minutes the SLO allows in 30 days |
| Issues that came back | The level each time the same cause returned for a client |

The demo clock counts 1 second as 1 minute. Set `GSC_CLOCK_SCALE=1` for real time and `GSC_STAGE_SECONDS` to change the pace.
