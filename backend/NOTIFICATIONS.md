# NEXUS — Event notification previews

Experimental branch only. No delivery, subscriptions, event writes, production hooks or merge.

## Data contract

The preview reads a local JSON list matching the current UrbanEvent export from the existing event service. Use a disposable local snapshot, not a live production volume. Required fields: id, category, severity, source, status, created_at (timezone-aware), location (latitude, longitude, segment_ids), impact_radius_m. No reporter name, title, free-form description, exact coordinates or event ID is sent to the generator.

The spatial query uses the same meter-based projection as the current event impact service. Manual segment IDs and intersecting segments are combined and checked against the graph. Radius zero has no spatial matches. This is exposure, not evidence of closure. Related reports share category and source and either a manual segment match or a distance of at most 200 m; this does not establish duplicate incidents. The default active-event window is 15 minutes. The preview processes at most ten events per invocation unless a specific event is selected.

## Local preview

From backend, with the virtual environment active:

    python -m pytest -q tests/
    python -m tools.preview_notifications evaluation/events_sample.json
    python -m tools.preview_notifications evaluation/events_sample.json --event-id EVENT_UUID --kind receipt

Use --kind resolved only with a resolved event. For a fixed event, the preview may select an older record explicitly; related events still use the recent window. The recent_digest kind summarizes possible relations around each selected event, not a global digest.

Configure NEXUS_GENERATOR_URL only for a trusted experimental Ollama service. Without it the draft uses rules. The generator shares the existing concurrency slot and returns a fallback on errors. Model output is only a draft; length and character checks do not certify semantic fidelity. Every draft requires review and has delivery_allowed false. No recipient is inferred from an anonymous visitor UUID.

## Remaining work

Verify actual inference, semantic fidelity, event-source adapter in the isolated environment, route impact with explicit hypothetical state changes, correlation using spatial matches on both events, persistent deduplication, consent and subscription ownership, delivery queue and Web Push transport. Do not activate any of these against production without approval.
