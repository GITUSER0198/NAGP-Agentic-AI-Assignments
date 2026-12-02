# Smart Incident Response Agent (n8n)

An n8n workflow that recommends which team should handle a production incident and the first
action the front desk should take.

## Deliverables

| Deliverable | File |
|---|---|
| Workflow export | `Smart-Incident-Response-Agent.json` |
| Demo video | `SmartIncidentResponseAgent-demo-DhruvGoel.mp4` (included in the zip upload, not in this repository) |

## Workflow

```
Manual Trigger -> Incident input -> Redact sensitive text -> Enrich context
  -> Incident Routing Agent (Gemini 2.5 Flash, team_directory tool)
  -> Load Team Directory -> Validate decision -> Format summary
```

| Step | Node | Description |
|---|---|---|
| Input | Manual Trigger, Incident input | Six sample incidents (INC-1 to INC-6) with `error_summary`, `specific_error`, `users_affected` and `minutes_since_start` |
| Redaction | Redact sensitive text | Masks email addresses, token-like strings (16 or more characters), phone numbers and long digit sequences. Tokens are masked before numbers so that keys are masked in full |
| Enrichment | Enrich context | Derives `severity_hint` and `urgency` (see Thresholds) |
| Routing | Incident Routing Agent | AI Agent node with a Google Sheets tool (`team_directory`) that reads the Team Directory tab |
| Validation | Load Team Directory, Validate decision | Confirms the team exists in the sheet, the first action fits the severity and the tone fits the urgency. Contacts and escalation channels are taken from the sheet |
| Output | Format summary | One row per incident: severity, urgency, team, on-call contact, escalation channel, additional team, first action, customer tone, reason and validation result |

## Thresholds

| Field | Rule |
|---|---|
| `severity_hint` | High: 100 or more customers. Medium: 10 to 99, or count not given. Low: under 10. Low is raised to medium after 180 minutes |
| `urgency` | New: under 30 minutes. Ongoing: 30 to 180 minutes. Prolonged: over 180 minutes |

## Setup

1. Import `Smart-Incident-Response-Agent.json` into n8n (**Import from File**).
2. Create a Google Sheet with a **Team Directory** tab and the columns `team`, `owns`,
   `typical_symptoms_reported`, `on_call_contact` and `escalation_channel`.
3. Select the sheet and a Google Sheets credential in the **team_directory** and
   **Load Team Directory** nodes.
4. Select a Gemini credential in the **Google Gemini Chat Model** node.
5. Run the workflow and view the **Format summary** output in Table view.
