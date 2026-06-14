"""Real data-source connectors for OptiStreamAI.

These map external sources to the per-stream feature frames consumed by
``optistreamai.pipeline.analyze_frames``:

  - base.aggregate_raw_to_frames / build_dataset_from_raw_events
      Generic path for any source that yields RawEvent objects (Pub/Sub, Kafka,
      files, webhooks).
  - bigquery.build_dataset_from_bigquery
      Aggregates a BigQuery events/minute table into feature frames.
  - pubsub.build_dataset_from_pubsub
      Pulls a batch of Pub/Sub messages, parses them to RawEvent, aggregates.

The GCP SDKs are imported lazily, so the base app runs without them installed.
Install the optional extras with: pip install -r requirements-connectors.txt
"""

__all__ = ["base", "bigquery", "pubsub"]
