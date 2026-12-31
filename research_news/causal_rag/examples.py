"""Reviewed answers. Each tuple must match a literal passage on the PDF page."""

# Topic number in catalog.TOPICS -> (paper identifier, physical page, quote, answer).
REVIEWED = {
    0: [
        ("2608.28324", 3, "each propensity prediction is obtained from a model estimated without using the corresponding observation",
         "交叉拟合把训练和预测分开。以倾向得分为例，每个样本的预测都来自没用过这个样本的模型。这样能减少在同一条观测上拟合和评价造成的依赖。"),
        ("2605.09462", 19, "remain insensitive to small perturbations in nuisance function estimation",
         "Neyman 正交性处理的是另一个问题。它让目标估计对辅助函数估计中的微小误差不那么敏感。前者安排数据怎么用，后者约束估计方程对误差的反应。"),
    ],
    1: [
        ("2609.01467", 6, "treated versus never treated, treated versus not-yet-treated, and treated versus already treated jurisdictions",
         "分期实施时，双向固定效应回归可能把已实施政策的地区也用作对照。如果政策效果随实施时间变化，对照组自身的政策效果就会进入比较。"),
        ("2610.39995", 2, "Even when all treatment effects are positive, the TWFE estimand can wind up negative",
         "当不同组或时期的效果有差异时，双向固定效应可能给部分效果负权重。极端情况下，即便每个真实效应都为正，汇总结果也可能为负。"),
    ],
    2: [
        ("2608.09329", 2, "Such extreme propensity scores inflate the variance of the IPW estimator",
         "若一类人接受处理的概率很低，少数实际接受处理的人就会得到很大的逆概率权重。这会放大估计的波动。"),
        ("2606.30976", 13, "AIPW, in contrast, incrementally lost precision: its root mean squared error roughly quadrupled (from 0.12 to 0.46)",
         "双重稳健也不能保证小样本中的精度。在这篇论文的模拟中，随着重叠变差，增广逆概率加权估计量（AIPW）的均方根误差从 0.12 升到 0.46。这个幅度只适用于该模拟设置。"),
    ],
    3: [
        ("2504.20686", 2, "Weak instruments undermine the reliability of conventional inference procedures",
         "工具变量与内生解释变量的关联很弱时，依靠它识别处理效应的信息有限，常规两阶段最小二乘法的 t 检验可能失去可靠性。"),
        ("2606.07871", 2, "In the presence of weak instruments, the commonly applied Wald- or t-test is known to suffer from size distortion.",
         "例如，把显著性水平设为 5%，在原假设成立时实际误拒的概率仍可能偏离 5%。这是解读常规 Wald 检验或 t 检验时要注意的风险。"),
    ],
    4: [
        ("2609.00350", 2, "assignment status for unit i is determined by whether a scalar running variable Zi crosses a known cutoff",
         "以一维清晰断点设计为例，处理分配由一个评分是否越过已知阈值决定。比较的是评分从两侧逼近阈值时的平均结果。"),
        ("2609.29249", 4, "Identification relies on the continuity of the conditional expectations of the potential outcomes at the cutoff",
         "关键假设是两种处理状态下的潜在结果均值都随评分在阈值处连续。这样，观察到的均值跳跃才可以解释为阈值处的平均处理效应。这个局部结论不能直接推广到远离阈值的人群。"),
    ],
    5: [
        ("10.1093_biomtc_ujag157", 3, "negative control exposures (NCE) known a priori to have no causal effect on the outcome",
         "负对照可用来检查未测混杂。先找一种按研究背景不应影响结局的暴露，或者找一个不应受处理影响的结局。观察到意外关联时，要检查偏差的来源。"),
        ("10.1093_biomtc_ujag157", 3, "valid proxies of unmeasured confounders to the extent that they are associated with the latter",
         "若负对照与未测混杂因素相关，它可能提供关于混杂的信息。要进一步校正偏差，还要论证相应方法的识别假设，单靠一次负对照检验无法完成校正。"),
    ],
    6: [
        ("2611.24143", 4, "the direct effect at exposure e compares m 1 (e) and m 0 (e)",
         "看直接效应时，固定邻居带来的暴露水平，只改变本人是否接受处理，比较两种状态下的平均结果。"),
        ("2608.22286", 6, "changing the number of treated neighbors while holding fixed the unit’s own treatment status and degree",
         "看溢出效应时，固定本人是否接受处理，改变邻居的处理情况。例如，固定一个人的邻居总数，比较有 1 位和有 3 位邻居接受处理时的结果分位数。"),
    ],
    7: [
        ("2609.08097", 6, "CNDE(X) = E{Y (1, M (0))− Y (0, M (0))|X}",
         "在这组分解中，先把每个人的中介变量固定在其未接受处理时会取的值 M(0)，只把处理从 0 改为 1。给定特征 X 后，结果的平均变化就是条件自然直接效应。"),
        ("2609.08097", 6, "CNIE(X) = E{Y (1, M (1)) − Y (1, M (0))|X}",
         "再把处理固定在 1，让中介从 M(0) 变为处理下的自然值 M(1)。由此带来的平均变化是条件自然间接效应。两步相加得到条件总效应。"),
    ],
    8: [
        ("2606.31954", 8, "The individual treatment effect (ITE) is defined as τi = Yi (1) − Yi (0)",
         "个体处理效应（ITE）是同一个人在接受处理和不接受处理两种状态下的潜在结果之差。通常只能观察到其中一个结果。"),
        ("2606.31954", 9, "conditional average treatment effect (CATE) as the target estimand, τ(x) = E[Y (1) − Y (0) | X = x]",
         "条件平均处理效应（CATE）是特征同为 X = x 的人群中，个体处理效应的平均值。即使这个平均值为正，也无法单凭它判断其中每个人都受益。"),
    ],
    9: [
        ("2605.20359", 2, "weighted combinations of untreated donors that match the treated unit’s pre-treatment outcome path",
         "先从未接受干预的单位中选取对照，给它们分配权重，让加权后的结果轨迹尽量贴近处理单位在干预前的轨迹。"),
        ("2607.08142", 2, "The resulting synthetic control represents the outcome the treated unit would have experienced in the absence of the intervention.",
         "干预后沿用这组权重，算出处理单位如果没有接受干预可能出现的结果。用实际结果减去这个合成对照的结果，得到估计的干预效应。关键在于原有关系在干预后仍然适用。"),
    ],
    10: [
        ("2606.05120", 1, "how strong unmeasured confounding needs to be to explain away an observational study’s conclusion",
         "先问一个可量化的问题，未测混杂要强到什么程度，原结论才会改变？在选定的敏感性模型下逐步增大假设的混杂强度，报告结论开始改变的临界值。"),
        ("2611.23568", 1, "the structure of unmeasured confounding affects sensitivity analysis",
         "还要说明模型假定哪些人受到多强的混杂。如果混杂强度在人群中有差异，用一个参数描述所有人可能会误判结论的稳健程度。"),
    ],
    11: [
        ("2610.31915", 9, "A1. Consistency: Yi = Yi (a) when Ai = a. A2. Exchangeability over A in the trial:",
         "先检查试验内部。论文采用的条件包括处理与潜在结果的一致性、试验内处理分配的条件可交换性，以及各类受试者接受每种处理的概率均为正。"),
        ("2610.31915", 9, "A4. Exchangeability over S: (Y (0), Y (1)) ⊥ S | X.",
         "再检查试验参与者和目标人群的可比性。论文假定，给定基线特征 X 后，潜在结果与是否参加试验相互独立。试验内随机分组本身不能保证这一点。"),
        ("2610.31915", 9, "A5. Positivity of trial participation: 0 < Pr(S = 1 | X) < 1",
         "还要检查人群重叠。若目标人群中的某一类人完全没有机会进入试验，单靠试验数据就缺少该类人群的直接比较依据。"),
    ],
}
