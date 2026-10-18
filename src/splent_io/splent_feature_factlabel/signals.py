"""Signal handlers for splent_feature_factlabel."""

from splent_framework.signals.signal_utils import connect_signal


@connect_signal("hubfile-created", "splent_feature_factlabel")
def enqueue_factlabel_computation(sender, hubfile_id, path, **kwargs):
    """When a hubfile is created, compute its fact label (full + light).

    After the commit: the signal comes while the new row is being flushed,
    and the computation reads it.
    """
    from splent_io.splent_feature_factlabel.tasks import FACTLABELS_TASK
    from splent_io.splent_feature_hubfile.tasks import run_task

    run_task(FACTLABELS_TASK, hubfile_id=hubfile_id, after_commit=True, timeout=5)
