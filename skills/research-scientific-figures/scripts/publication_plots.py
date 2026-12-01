"""Publication frames for a matched two-condition sweep and a four-cohort ranking."""
from math import ceil, floor

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator


CURVES = {
    "relational-features": ("#16C33A", "o"),
    "categorical-features": ("#243E63", "s"),
    "propagation": ("#7652B3", "D"),
}
GUIDES = {
    "feed-forward": "#E69500",
    "linear": "#F04B2F",
    "relational-vote": "#60676E",
}
SUBGROUPS = (("#1F77B4", "o"), ("#FF7F0E", "s"), ("#2CA02C", "^"), ("#D62728", "D"))
BAR_COLORS = {
    "categorical-features": "#243957",
    "relational-features": "#08E92E",
    "linear": "#D52222",
    "feed-forward": "#FFAF00",
    "propagation": "#61458D",
}


def _line_axes(axis, labels, xlabel, ylabel, bounds, ticks):
    axis.set(
        xlim=(-.18, len(labels) - .82), ylim=bounds, yticks=ticks,
        xticks=range(len(labels)), xticklabels=labels,
        xlabel=xlabel, ylabel=ylabel,
    )
    axis.xaxis.label.set_size(7.5)
    axis.yaxis.label.set_size(7.5)
    axis.tick_params(labelsize=6.6, length=2.3, width=.5, color="#161616")
    axis.spines[["top", "right"]].set_visible(False)
    for edge in ("bottom", "left"):
        axis.spines[edge].set(linewidth=.5, color="#161616")
    axis.grid(axis="y", color="#d0d0d0", linewidth=.45)
    axis.set_axisbelow(True)


def matched_curves(
    rows, settings, subgroup_order, *, xlabel, aggregate_label, subgroup_label,
    aggregate_bounds, aggregate_ticks, subgroup_bounds, subgroup_ticks,
):
    """Render two rows with fixed data-role colors and paired evidence columns.

    Each row supplies tag, curves and guides keyed by roles, and subgroups keyed
    by the caller's caption labels. Curve and subgroup entries supply label,
    mean and sd sequences. Guide entries supply label and a scalar mean.
    Use the same roles in both rows. The caller chooses defensible shared
    column limits from the actual measured values and intervals.
    """
    if len(rows) != 2 or len(subgroup_order) > len(SUBGROUPS):
        raise ValueError("The paired frame expects two conditions and at most four subgroups.")

    figure = Figure(figsize=(7.15, 5.45), facecolor="white")
    aggregate_legend, subgroup_legend = [], []
    for row_index, (row, y) in enumerate(zip(rows, (.520, .100))):
        left = figure.add_axes((.094, y, .373, .278))
        right = figure.add_axes((.608, y, .374, .278))
        _line_axes(left, settings, xlabel, aggregate_label, aggregate_bounds, aggregate_ticks)
        _line_axes(right, settings, xlabel, subgroup_label, subgroup_bounds, subgroup_ticks)
        for view, x in enumerate((.010, .525), 1):
            figure.text(x, y + .300, rf"${{{{\mathbf{{{row['tag']}}}}}}}_{{{view}}}$", fontsize=9, va="bottom")

        x_positions = range(len(settings))
        for role, (color, marker) in CURVES.items():
            if role not in row["curves"]:
                continue
            item = row["curves"][role]
            means, deviations = item["mean"], item["sd"]
            if len(means) != len(settings) or len(deviations) != len(settings):
                raise ValueError(f"Incomplete curve {role}.")
            low = [m - s for m, s in zip(means, deviations)]
            high = [m + s for m, s in zip(means, deviations)]
            left.fill_between(x_positions, low, high, color=color, alpha=.13, linewidth=0)
            left.plot(x_positions, means, color=color, marker=marker, ms=2.65, lw=1.05)
            if row_index == 0:
                aggregate_legend.append(Line2D([], [], color=color, marker=marker, ms=2.65, lw=1.05, label=item["label"]))
        for role, color in GUIDES.items():
            if role not in row["guides"]:
                continue
            item = row["guides"][role]
            left.axhline(item["mean"], color=color, linestyle=":", linewidth=.90)
            if row_index == 0:
                aggregate_legend.append(Line2D([], [], color=color, linestyle=":", lw=.90, label=item["label"]))
        for group, (color, marker) in zip(subgroup_order, SUBGROUPS):
            item = row["subgroups"][group]
            right.errorbar(
                x_positions, item["mean"], yerr=item["sd"], color=color,
                marker=marker, lw=.84, ms=2.8, elinewidth=.58, capsize=1.25,
            )
            if row_index == 0:
                subgroup_legend.append(Line2D([], [], color=color, marker=marker, ms=2.8, lw=.84, label=group))

    for center, handles in ((.270, aggregate_legend), (.770, subgroup_legend)):
        figure.legend(handles=handles, loc="upper center", bbox_to_anchor=(center, .968),
                      ncol=2, frameon=False, fontsize=6.1, handlelength=1.60, columnspacing=1.1)
    return figure


def cohort_bars(panels, *, ylabel, xlabel="Model"):
    """Render four independently ranked cohorts in the supplied presentation order.

    Each panel supplies a title and methods keyed by the five BAR_COLORS roles.
    Each method supplies label, mean and sd. The same method labels must be used
    in all four panels. Numeric inputs are bounded 0-to-1 outcomes.
    """
    if len(panels) != 4:
        raise ValueError("The cohort frame expects four panels.")
    figure = Figure(figsize=(10.0, 5.0), facecolor="white")
    bounds = ((.057, .502, .451, .360), (.543, .502, .452, .360),
              (.057, .077, .451, .360), (.543, .077, .452, .360))
    for index, (panel, rectangle) in enumerate(zip(panels, bounds)):
        axis = figure.add_axes(rectangle, facecolor="#E9E9F2")
        methods = panel["methods"]
        if set(methods) != set(BAR_COLORS):
            raise ValueError("Each panel needs the same five declared roles.")
        listed = sorted(methods.items(), key=lambda item: item[1]["mean"], reverse=True)
        means = [method["mean"] for _, method in listed]
        deviations = [method["sd"] for _, method in listed]
        low_interval = min(m - s for m, s in zip(means, deviations))
        floor_value = max(0, floor(min(min(means) - .13, low_interval - .012) * 100) / 100)
        top = max(1.06, ceil((max(m + s for m, s in zip(means, deviations)) + .04) * 100) / 100)
        axis.bar(
            range(len(listed)), means, width=.80,
            color=[BAR_COLORS[role] for role, _ in listed],
            edgecolor="white", linewidth=.6, yerr=deviations,
            error_kw={"ecolor": "#171717", "elinewidth": .6, "capsize": 2, "capthick": .6},
            zorder=2,
        )
        for x, (mean, sd) in enumerate(zip(means, deviations)):
            axis.text(x, (mean + floor_value) / 2, f"{mean:.4f}",
                      rotation=90, ha="center", va="center", color="white", fontsize=10)
            axis.text(x, mean + sd + .013, f"{sd:.2f}", ha="center", va="bottom", fontsize=7.8)
        axis.set(xlim=(-.64, len(listed) - .35), ylim=(floor_value, top), xticks=range(len(listed)))
        axis.set_xticklabels([])
        axis.tick_params(axis="both", length=0, labelsize=8.4, pad=4)
        axis.yaxis.set_major_locator(MultipleLocator(.1))
        axis.grid(color="white", linewidth=.65)
        axis.set_axisbelow(True)
        for spine in axis.spines.values():
            spine.set_visible(False)
        axis.set_title(panel["title"], fontsize=13.5, pad=2)
        figure.text(rectangle[0] - .023, rectangle[1] + rectangle[3] + .013,
                    chr(ord("A") + index), fontsize=11, ha="center", va="bottom")

    handles = [
        Line2D([], [], lw=1.2, color=color, label=panels[0]["methods"][role]["label"])
        for role, color in BAR_COLORS.items()
    ]
    figure.legend(handles=handles, loc="upper center", bbox_to_anchor=(.515, .992),
                  ncol=5, fontsize=10.0, frameon=True, framealpha=1,
                  facecolor="#E9E9F2", edgecolor="#D5D5DC", columnspacing=1.8)
    figure.text(.012, .49, ylabel, rotation=90, ha="center", va="center", fontsize=12.5)
    figure.text(.52, .024, xlabel, ha="center", va="center", fontsize=12.5)
    return figure


def calibration_frame(category_count):
    """Lay out a probability matrix, lower-pair grid and two response axes.

    Return figure, matrix axis, color-bar axis, axes keyed by (row, column)
    for the lower triangle, and the upper and lower response axes.
    The caller supplies arrays, labels and units after selecting the data.
    """
    if not 2 <= category_count <= 5:
        raise ValueError("The triangular calibration frame supports two to five categories.")
    figure = Figure(figsize=(7.3, 6.15), facecolor="white")
    matrix = figure.add_axes((.133, .615, .251, .298))
    scale = figure.add_axes((.104, .615, .015, .298))
    upper = figure.add_axes((.533, .609, .441, .305))
    lower = figure.add_axes((.533, .085, .441, .421))

    x_step = .373 / category_count
    y_step = .444 / category_count
    pair_axes = {
        (i, j): figure.add_axes((
            .122 + j * x_step, .085 + (category_count - 1 - i) * y_step,
            .72 * x_step, .77 * y_step,
        ), facecolor="#E9E9F2")
        for i in range(category_count)
        for j in range(i + 1)
    }
    for symbol, x, y in (("A", .035, .949), ("B", .035, .552),
                         ("C", .493, .949), ("D", .493, .552)):
        figure.text(x, y, symbol, ha="center", va="center", color="white",
                    fontweight="bold", fontsize=8.2,
                    bbox={"boxstyle": "circle,pad=.37", "fc": "#253957", "ec": "none"})
    return figure, matrix, scale, pair_axes, upper, lower



def response_panel_limits(series, tick_step, *, margin=.018):
    """Return a local unit-score frame containing all shown dispersion bands."""
    limits = [
        (mean - sd, mean + sd)
        for row in series for mean, sd in zip(row["mean"], row["sd"])
    ]
    if not limits or tick_step <= 0:
        raise ValueError("Provide response series and a positive tick interval.")
    lower = min(low for low, _ in limits)
    upper = max(high for _, high in limits)
    tick_indices = range(ceil(max(0., lower - margin) / tick_step) - 1,
                         floor(min(1., upper + margin) / tick_step) + 1)
    ticks = [round(i * tick_step, 10) for i in tick_indices if i >= 0]
    bottom = min(ticks[0], lower - margin)
    return (bottom, upper + margin), ticks
