"""Loss and score curves for a run."""

from pathlib import Path


def loss_curves(history: list[dict], path: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")  # draw to a file; no window or display is needed
    from matplotlib import pyplot

    epochs = [h["epoch"] for h in history]
    scored = "macro_f1" in history[0]
    figure, axes = pyplot.subplots(1, 2 if scored else 1, figsize=(10 if scored else 5.5, 4),
                                   squeeze=False)
    left = axes[0][0]
    left.plot(epochs, [h["train_loss"] for h in history], marker="o", label="train")
    left.plot(epochs, [h["val_loss"] for h in history], marker="o", label="validation")
    left.set_xlabel("epoch")
    left.set_ylabel("loss")
    left.legend()
    if scored:
        right = axes[0][1]
        for name in sorted(k for k in history[0] if k.endswith("macro_f1")):
            right.plot(epochs, [h[name] for h in history], marker="o", label=name)
        right.set_xlabel("epoch")
        right.set_ylim(0, 1)
        right.legend(fontsize=8)
    figure.suptitle(title)
    figure.tight_layout()
    figure.savefig(path, dpi=110)
    pyplot.close(figure)
