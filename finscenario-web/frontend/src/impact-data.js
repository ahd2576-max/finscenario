export function buildImpact(issue, choice) {
  const [, goal, assumption, chain, risk, alternative] = issue.scenarios[choice];
  const steps = chain.split('|');
  const node = (id, label, icon, reason, direction, effect, tone = 'neutral') => ({
    id, label, icon, reason, indicator: issue.indicator, direction, effect, tone,
  });
  const layers = steps.map((label, index) => [node(
    `step-${index}`, label, 'chart',
    index === 0 ? goal : '앞 단계의 변화가 실제로 나타나는지 확인합니다.',
    '조건부', index === 0 ? goal : label, index === steps.length - 1 ? 'expected' : 'neutral',
  )]);
  const branches = [
    node('risk', '전달이 약해지는 경로', 'branch', risk, '기대효과 약화 가능', risk, 'risk'),
    node('alternative', '달라질 수 있는 경로', 'branch', alternative, '조건에 따라 달라짐', alternative, 'uncertain'),
  ];
  const finance = issue.actors.map(([actor, effect]) => ['people', actor, effect, issue.company]);
  return { assumption, goal, layers, branchIndex: Math.max(0, layers.length - 2), branches, finance };
}
