"""Gráficos em SVG gerados em Python puro (sem matplotlib).

Justificativa: o ambiente do projeto não inclui bibliotecas de gráficos e a
avaliação só precisa de barras e mapas de calor simples. Gerar SVG por código evita
uma dependência nova e produz arquivos determinísticos (texto), reproduzíveis
byte a byte para a mesma entrada.
"""

from collections.abc import Mapping, Sequence
from typing import Final
from xml.sax.saxutils import escape

COLORS: Final[tuple[str, ...]] = ("#4C78A8", "#F58518", "#54A24B", "#B279A2")
FONT: Final = "font-family='Arial, Helvetica, sans-serif'"


def _text(x: float, y: float, content: str, size: int = 12, anchor: str = "middle",
          weight: str = "normal", fill: str = "#222", rotate: float | None = None) -> str:
    transform = f" transform='rotate({rotate} {x:.1f} {y:.1f})'" if rotate else ""
    return (
        f"<text x='{x:.1f}' y='{y:.1f}' font-size='{size}' text-anchor='{anchor}' "
        f"font-weight='{weight}' fill='{fill}' {FONT}{transform}>{escape(content)}</text>"
    )


def _svg(width: int, height: int, body: Sequence[str]) -> str:
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
        f"viewBox='0 0 {width} {height}'>\n"
        f"<rect width='{width}' height='{height}' fill='white'/>\n"
        + "\n".join(body)
        + "\n</svg>\n"
    )


def grouped_bar_chart(
    title: str,
    groups: Sequence[str],
    series: Mapping[str, Sequence[float]],
    errors: Mapping[str, Sequence[float]] | None = None,
    subtitle: str = "",
    y_label: str = "valor",
    y_max: float = 1.0,
) -> str:
    """Barras agrupadas (uma série por agente) com barras de erro opcionais."""
    width, height = 760, 440
    left, right, top, bottom = 70, 20, 80, 70
    plot_w, plot_h = width - left - right, height - top - bottom
    names = list(series)
    group_w = plot_w / len(groups)
    bar_w = group_w * 0.8 / len(names)

    def y_of(value: float) -> float:
        return top + plot_h * (1 - min(max(value, 0.0), y_max) / y_max)

    body = [_text(width / 2, 28, title, 16, weight="bold")]
    if subtitle:
        body.append(_text(width / 2, 48, subtitle, 11, fill="#555"))
    for tick in range(0, 6):
        value = y_max * tick / 5
        y = y_of(value)
        body.append(
            f"<line x1='{left}' y1='{y:.1f}' x2='{width - right}' y2='{y:.1f}' "
            "stroke='#ddd'/>"
        )
        body.append(_text(left - 8, y + 4, f"{value:.1f}", 11, anchor="end"))
    body.append(_text(18, top + plot_h / 2, y_label, 12, rotate=-90))

    for g, group in enumerate(groups):
        group_x = left + g * group_w + group_w * 0.1
        for s, name in enumerate(names):
            value = series[name][g]
            x = group_x + s * bar_w
            y = y_of(value)
            body.append(
                f"<rect x='{x:.1f}' y='{y:.1f}' width='{bar_w * 0.92:.1f}' "
                f"height='{top + plot_h - y:.1f}' fill='{COLORS[s % len(COLORS)]}'/>"
            )
            body.append(_text(x + bar_w * 0.46, y - 4, f"{value:.2f}", 10))
            if errors is not None and name in errors:
                err = errors[name][g]
                cx = x + bar_w * 0.46
                body.append(
                    f"<line x1='{cx:.1f}' y1='{y_of(value - err):.1f}' x2='{cx:.1f}' "
                    f"y2='{y_of(value + err):.1f}' stroke='#222' stroke-width='1.5'/>"
                )
        body.append(
            _text(left + g * group_w + group_w / 2, top + plot_h + 20, group, 12)
        )

    legend_x = left
    for s, name in enumerate(names):
        body.append(
            f"<rect x='{legend_x}' y='{height - 28}' width='12' height='12' "
            f"fill='{COLORS[s % len(COLORS)]}'/>"
        )
        body.append(_text(legend_x + 18, height - 18, name, 12, anchor="start"))
        legend_x += 30 + 8 * len(name)
    body.append(
        f"<line x1='{left}' y1='{top + plot_h}' x2='{width - right}' y2='{top + plot_h}' "
        "stroke='#222'/>"
    )
    return _svg(width, height, body)


def confusion_matrices_chart(
    title: str,
    matrices: Mapping[str, Sequence[Sequence[int]]],
    labels: Sequence[str],
    subtitle: str = "",
) -> str:
    """Mapas de calor lado a lado (linhas = classe real, colunas = predita)."""
    cell = 52
    n = len(labels)
    panel_w = cell * n + 60
    gap = 24
    width = len(matrices) * panel_w + (len(matrices) - 1) * gap + 40
    height = cell * n + 170
    body = [_text(width / 2, 26, title, 16, weight="bold")]
    if subtitle:
        body.append(_text(width / 2, 44, subtitle, 11, fill="#555"))

    for p, (name, matrix) in enumerate(matrices.items()):
        origin_x = 20 + p * (panel_w + gap) + 40
        origin_y = 110
        body.append(_text(origin_x + cell * n / 2, 76, name, 13, weight="bold"))
        body.append(_text(origin_x + cell * n / 2, 94, "classe predita", 11, fill="#555"))
        body.append(
            _text(origin_x - 36, origin_y + cell * n / 2, "classe real", 11,
                  fill="#555", rotate=-90)
        )
        for c, label in enumerate(labels):
            body.append(_text(origin_x + c * cell + cell / 2, origin_y - 6, label, 11))
        for r, label in enumerate(labels):
            body.append(
                _text(origin_x - 8, origin_y + r * cell + cell / 2 + 4, label, 11,
                      anchor="end")
            )
            row_total = sum(matrix[r]) or 1
            for c in range(n):
                value = matrix[r][c]
                intensity = value / row_total
                shade = int(255 - 175 * intensity)
                fill = f"rgb({shade},{min(255, shade + 20)},255)"
                text_fill = "white" if intensity > 0.6 else "#222"
                x, y = origin_x + c * cell, origin_y + r * cell
                body.append(
                    f"<rect x='{x}' y='{y}' width='{cell}' height='{cell}' "
                    f"fill='{fill}' stroke='white'/>"
                )
                body.append(_text(x + cell / 2, y + cell / 2 + 5, str(value), 14,
                                  fill=text_fill))
    body.append(
        _text(width / 2, height - 12,
              "A cor indica a fração de cada classe real (linha) atribuída a cada coluna.",
              10, fill="#555")
    )
    return _svg(width, height, body)

