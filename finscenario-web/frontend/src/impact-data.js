export function buildImpact(issue, choice) {
  const [, goal, assumption, chain, risk, alternative] = issue.scenarios[choice];
  const steps = chain.split('|');
  const layers = steps.map((label, index) => [{
    id: `step-${index}`, label, icon: 'chart',
    reason: index === 0 ? goal : '앞 단계의 변화가 실제로 나타나는지 확인합니다.',
    indicator: issue.indicator, direction: '조건부',
    effect: index === 0 ? goal : label,
    tone: index === steps.length - 1 ? 'expected' : 'neutral',
  }]);
  const branches = [
    { id: 'risk', label: '전달이 약해지는 경로', icon: 'branch', reason: risk, indicator: issue.indicator,
      direction: '기대효과 약화 가능', effect: risk, tone: 'risk' },
    { id: 'alternative', label: '달라질 수 있는 경로', icon: 'branch', reason: alternative, indicator: issue.indicator,
      direction: '조건에 따라 달라짐', effect: alternative, tone: 'uncertain' },
  ];
  const finance = issue.actors.map(([actor, effect]) => ['people', actor, effect, issue.company]);
  return { assumption, goal, layers, branchIndex: Math.max(0, layers.length - 2), branches, finance };
}
