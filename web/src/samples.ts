// Sample questions: the recorded questions from /api/questions, in the order the demo offers them,
// each with a short label for its button. The first one is the question the demo opens on: a
// short, practical one (which pumps a spare part fits). A question not listed here keeps its full
// text and goes last.
const SAMPLES: { match: RegExp; label: string }[] = [
  { match: /compatible with seal kit SK-40/i, label: "Which pumps fit seal kit SK-40?" },
  { match: /make up pump set PS-1/i, label: "What is in pump set PS-1?" },
  { match: /motor does pump P-200 require/i, label: "Which motor and drive does P-200 need?" },
  { match: /fluid temperature of pump P-200/i, label: "Max. temperature of P-200 (sources disagree)" },
  { match: /flow rate of P-200/i, label: "Max. flow rate of P-200?" },
  { match: /standards does drive D7-075/i, label: "Which standards does D7-075 meet?" },
];

const rank = (question: string) => {
  const i = SAMPLES.findIndex((s) => s.match.test(question));
  return i === -1 ? SAMPLES.length : i;
};

export const sampleLabel = (question: string) =>
  SAMPLES.find((s) => s.match.test(question))?.label ?? question;

export const orderSamples = (questions: string[]) =>
  [...questions].sort((a, b) => rank(a) - rank(b));
