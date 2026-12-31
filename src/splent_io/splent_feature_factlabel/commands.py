"""CLI commands contributed by splent_feature_factlabel (the factlabel:*
and metrics:* commands).

Exposed under the ``feature:factlabel`` group::

    splent feature:factlabel generate [--force] [--light]
    splent feature:factlabel pending
    splent feature:factlabel metrics-status
    splent feature:factlabel metrics-backfill [--force] [--limit N]
"""

from __future__ import annotations

import click


@click.command(
    "generate",
    help="Generate FactLabels for hubfiles. By default, only missing ones. Use --force to regenerate all.",
)
@click.option(
    "--force",
    is_flag=True,
    help="Delete all existing FactLabels and regenerate them.",
)
@click.option(
    "--light",
    is_flag=True,
    help="Generate light FactLabels (light_fact_label=True).",
)
@click.option(
    "--timeout",
    default=5,
    show_default=True,
    type=int,
    help="Timeout (in seconds) for each FactLabel task (kept for compatibility).",
)
def generate(force, light, timeout):
    from splent_io.splent_feature_factlabel.repositories import ModelFileRepository
    from splent_io.splent_feature_factlabel.services import FactlabelService
    from splent_io.splent_feature_factlabel.tasks import compute_factlabel

    if force:
        click.echo(click.style("🗑️ Deleting all existing FactLabels...", fg="cyan"))
        updated = FactlabelService().delete_all()
        click.echo(
            click.style(f"✅ Cleared FactLabels for {updated} hubfiles.", fg="yellow")
        )

        hubfiles = ModelFileRepository().by_size()
        click.echo(
            click.style(
                f"🔄 Regenerating FactLabels for {len(hubfiles)} hubfiles.", fg="cyan"
            )
        )
    else:
        click.echo(
            click.style("🔎 Looking for hubfiles without FactLabel...", fg="cyan")
        )
        hubfiles = ModelFileRepository().without_label().all()

        if not hubfiles:
            click.echo(
                click.style("✅ All hubfiles already have FactLabels!", fg="green")
            )
            return

        click.echo(
            click.style(
                f"Found {len(hubfiles)} hubfiles missing FactLabels.", fg="yellow"
            )
        )

    # One after the other, in this process: a background thread would die
    # with the command.
    count_enqueued = 0
    for hubfile in hubfiles:
        try:
            compute_factlabel(hubfile_id=hubfile.id, light_fact_label=light)
            count_enqueued += 1
            click.echo(
                click.style(f"✅ Hubfile {hubfile.id} FactLabel computed", fg="cyan")
            )
        except Exception as e:
            click.echo(
                click.style(f"❌ Could not compute Hubfile {hubfile.id}: {e}", fg="red")
            )

    click.echo(click.style(f"\n🎉 Computed {count_enqueued} FactLabels.", fg="green"))


@click.command(
    "pending",
    help="Show how many hubfiles are missing FactLabels.",
)
def pending():
    from splent_io.splent_feature_factlabel.repositories import ModelFileRepository

    missing = ModelFileRepository().without_label().count()

    if missing == 0:
        click.echo(
            click.style(
                "✅ No pending FactLabels. All hubfiles are up to date!", fg="green"
            )
        )
    else:
        click.echo(
            click.style(
                f"⌛ There are {missing} hubfiles pending FactLabel generation.",
                fg="yellow",
            )
        )


@click.command(
    "metrics-status",
    help="Show how many hubfiles have extracted metrics vs. pending vs. errored.",
)
def metrics_status():
    from splent_io.splent_feature_factlabel.metrics_extraction import EXTRACTOR_VERSION
    from splent_io.splent_feature_factlabel.repositories import (
        FactLabelRepository,
        HubfileMetricsRepository,
        ModelFileRepository,
    )

    metrics = HubfileMetricsRepository()
    total = ModelFileRepository().count()
    with_factlabel = FactLabelRepository().how_many_made()
    metrics_total, metrics_ok, metrics_errored = metrics.tally()
    metrics_stale = metrics.how_many_not_extracted_by(EXTRACTOR_VERSION)
    pending = with_factlabel - metrics_total

    click.echo(click.style("📊 Hubfile metrics status", fg="cyan", bold=True))
    click.echo(f"  Hubfiles total:           {total}")
    click.echo(f"  Hubfiles with factlabel:  {with_factlabel}")
    click.echo(f"  Metrics rows total:       {metrics_total}")
    click.echo(click.style(f"  ✅ OK rows:               {metrics_ok}", fg="green"))
    click.echo(
        click.style(f"  ⚠️  Errored rows:          {metrics_errored}", fg="yellow")
    )
    click.echo(
        click.style(f"  🕓 Stale (need re-extract): {metrics_stale}", fg="yellow")
    )
    click.echo(click.style(f"  ⏳ Pending extraction:    {pending}", fg="cyan"))


@click.command(
    "metrics-backfill",
    help=(
        "Extract hubfile_metrics from existing Hubfile.factlabel_json payloads. "
        "By default, only processes hubfiles missing a row or with stale "
        "extractor_version. Use --force to re-process every hubfile with a "
        "fact label."
    ),
)
@click.option(
    "--force",
    is_flag=True,
    help="Re-extract metrics for every hubfile that has a factlabel_json.",
)
@click.option(
    "--limit",
    type=int,
    default=None,
    help="Process at most N hubfiles. Useful for smoke-testing before a full run.",
)
@click.option(
    "--batch-size",
    type=int,
    default=200,
    show_default=True,
    help="Commit after N rows. Lower values trade throughput for memory.",
)
def metrics_backfill(force: bool, limit: int | None, batch_size: int):
    from splent_framework.db import db
    from splent_io.splent_feature_factlabel.metrics_extraction import (
        EXTRACTOR_VERSION,
        extract_metrics,
    )
    from splent_io.splent_feature_factlabel.metrics_sync import save_metrics
    from splent_io.splent_feature_factlabel.repositories import FactLabelRepository

    # Without --force, hubfiles with no metrics row, OR with one whose
    # extractor_version is older than the current. Stale rows happen when
    # EXTRACTOR_VERSION is bumped to fix an extraction bug — backfilling
    # without --force then refreshes them automatically.
    payloads = FactLabelRepository().payloads(
        not_extracted_by=None if force else EXTRACTOR_VERSION, limit=limit
    )
    total = payloads.count()
    if total == 0:
        click.echo(
            click.style(
                "✅ Nothing to do. Every fact label already has a fresh metrics row.",
                fg="green",
            )
        )
        return

    click.echo(
        click.style(
            f"🔧 Backfilling metrics for {total} hubfile(s) (force={force}, batch={batch_size})…",
            fg="cyan",
        )
    )

    processed = ok = errored = failed = 0
    pending_in_batch = 0

    # Take the full id list up front: the yield_per cursor can't survive a
    # `rollback()` mid-iteration (MariaDB closes the unbuffered result),
    # and we need the option to rollback per-row when an INSERT fails
    # (e.g. a fact label reports a value that overflows a column). Ids are
    # small; loading 1e6 of them is still a handful of MB.
    ids_and_payloads = payloads.all()

    for hubfile_id, raw in ids_and_payloads:
        fields = extract_metrics(raw)
        try:
            save_metrics(hubfile_id, fields)
            db.session.flush()
        except Exception as e:
            # Keep the whole backfill going when a single hubfile's payload
            # doesn't fit the schema — mark that one as errored and move on.
            db.session.rollback()
            failed += 1
            click.echo(click.style(f"  ✖ hubfile {hubfile_id}: {e}", fg="red"))
            # Store the failure in the row so `metrics-status` counts it.
            try:
                save_metrics(
                    hubfile_id,
                    {
                        "extractor_version": fields.get("extractor_version", "1"),
                        "parse_error": f"db insert failed: {e}"[:2000],
                    },
                )
                db.session.flush()
            except Exception:
                db.session.rollback()
            continue

        processed += 1
        pending_in_batch += 1
        if fields.get("parse_error"):
            errored += 1
        else:
            ok += 1

        if pending_in_batch >= batch_size:
            db.session.commit()
            pending_in_batch = 0
            click.echo(
                click.style(
                    f"  …{processed}/{total} processed (ok={ok}, errored={errored}, failed={failed})",
                    fg="cyan",
                )
            )

    if pending_in_batch or failed:
        db.session.commit()

    click.echo(
        click.style(
            f"\n🎉 Done. {processed} processed — {ok} OK, {errored} with parse errors, {failed} DB-insert failures.",
            fg="green",
        )
    )


cli_commands = [generate, pending, metrics_status, metrics_backfill]
