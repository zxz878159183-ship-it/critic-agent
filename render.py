from html import escape
from typing import Iterable

from contract import DecisionContract, SolutionPath


def _bullets(items: Iterable[str], indent: str = "  - ") -> str:
    values = [str(item).strip() for item in items if str(item).strip()]
    if not values:
        return f"{indent}（无）"
    return "\n".join(f"{indent}{item}" for item in values)


def _path_by_label(contract: DecisionContract, label: str) -> SolutionPath | None:
    for path in contract.solution_paths:
        if path.label == label:
            return path
    return None


def _render_path_text(title: str, path: SolutionPath | None) -> str:
    if path is None:
        return f"{title}\n  （未提供）"

    return "\n".join(
        [
            title,
            f"  成本区间：{path.cost_band}",
            f"  时间范围：{path.time_horizon}",
            "  步骤：",
            _bullets(path.steps, "    - "),
            f"  优点：{path.why_it_might_work}",
            f"  缺点：{path.why_it_might_fail}",
        ]
    )


def render(contract: DecisionContract) -> str:
    conventional = _path_by_label(contract, "conventional")
    unconventional = _path_by_label(contract, "unconventional")
    uncertain_points = contract.evidence.uncertain_points

    sections = [
        "我理解你真正想优化的是……\n"
        f"{contract.problem_frame.inferred_goal}\n"
        f"更准确地说，你实际在优化的是：{contract.extensions.really_optimizing_for}",
        "先批判\n"
        "优势：\n"
        f"{_bullets(contract.critique.advantages)}\n"
        "缺点：\n"
        f"{_bullets(contract.critique.disadvantages)}\n"
        "你可能忽略的点：\n"
        f"  {contract.critique.strongest_objection}",
        "换个角度\n"
        f"{contract.extensions.alternative_framing}\n"
        "另一种思考：\n"
        f"{_bullets(contract.extensions.counterfactuals)}",
        "两条路径\n"
        f"{_render_path_text('方法一', conventional)}\n\n"
        f"{_render_path_text('方法二', unconventional)}",
        "我的建议\n"
        f"决策：{contract.recommended_plan.decision}\n"
        "未来 7 天：\n"
        f"{_bullets(contract.recommended_plan.next_7_days)}\n"
        "未来 30 天：\n"
        f"{_bullets(contract.recommended_plan.next_30_days)}\n"
        "指标：\n"
        f"{_bullets(contract.recommended_plan.metrics)}\n"
        "Kill 条件：\n"
        f"{_bullets(contract.recommended_plan.kill_criteria)}",
    ]

    if uncertain_points:
        sections.append("不确定的地方\n" f"{_bullets(uncertain_points)}")

    return "\n\n" + ("\n\n" + "=" * 48 + "\n\n").join(sections) + "\n"


def _html_list(items: Iterable[str]) -> str:
    values = [escape(str(item).strip()) for item in items if str(item).strip()]
    if not values:
        return '<p class="muted">（无）</p>'
    return "<ul>" + "".join(f"<li>{item}</li>" for item in values) + "</ul>"


def _render_path_html(title: str, path: SolutionPath | None, modifier: str) -> str:
    if path is None:
        return f'<article class="path {modifier}"><h3>{escape(title)}</h3><p class="muted">未提供</p></article>'

    return f"""
    <article class="path {modifier}">
      <div class="path-label">{escape(title)}</div>
      <div class="chips">
        <span>{escape(path.cost_band)}</span>
        <span>{escape(path.time_horizon)}</span>
      </div>
      <h4>执行步骤</h4>
      {_html_list(path.steps)}
      <h4>优点</h4>
      <p>{escape(path.why_it_might_work)}</p>
      <h4>缺点</h4>
      <p>{escape(path.why_it_might_fail)}</p>
    </article>
    """


def render_html(contract: DecisionContract) -> str:
    conventional = _path_by_label(contract, "conventional")
    unconventional = _path_by_label(contract, "unconventional")
    uncertain_html = ""
    if contract.evidence.uncertain_points:
        uncertain_html = f"""
        <section class="result-section quiet" style="--i: 5">
          <div class="section-kicker">06 / 不确定的地方</div>
          {_html_list(contract.evidence.uncertain_points)}
        </section>
        """

    return f"""
    <section class="result-section lead" style="--i: 0">
      <div class="section-kicker">01 / 真实意图</div>
      <blockquote>{escape(contract.problem_frame.inferred_goal)}</blockquote>
      <p>更准确地说，你实际在优化的是：{escape(contract.extensions.really_optimizing_for)}</p>
    </section>

    <section class="result-section critique" style="--i: 1">
      <div class="section-kicker">02 / 批判</div>
      <div class="split">
        <div>
          <h3>优势</h3>
          {_html_list(contract.critique.advantages)}
        </div>
        <div class="risk">
          <h3>缺点</h3>
          {_html_list(contract.critique.disadvantages)}
        </div>
      </div>
      <blockquote class="objection">你可能忽略的点：{escape(contract.critique.strongest_objection)}</blockquote>
    </section>

    <section class="result-section angle" style="--i: 2">
      <div class="section-kicker">03 / 换个角度</div>
      <p>{escape(contract.extensions.alternative_framing)}</p>
      <h3>另一种思考</h3>
      {_html_list(contract.extensions.counterfactuals)}
    </section>

    <section class="result-section" style="--i: 3">
      <div class="section-kicker">04 / 两条路径</div>
      <div class="paths">
        {_render_path_html("方法一", conventional, "conventional")}
        {_render_path_html("方法二", unconventional, "unconventional")}
      </div>
    </section>

    <section class="result-section verdict" style="--i: 4">
      <div class="section-kicker">05 / 我的建议</div>
      <p class="decision">{escape(contract.recommended_plan.decision)}</p>
      <div class="split">
        <div>
          <h3>未来 7 天</h3>
          {_html_list(contract.recommended_plan.next_7_days)}
        </div>
        <div>
          <h3>未来 30 天</h3>
          {_html_list(contract.recommended_plan.next_30_days)}
        </div>
      </div>
      <h3>指标</h3>
      {_html_list(contract.recommended_plan.metrics)}
      <h3 class="kill-title">Kill 条件</h3>
      <div class="kill-list">{_html_list(contract.recommended_plan.kill_criteria)}</div>
    </section>
    {uncertain_html}
    """
