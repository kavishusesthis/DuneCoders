// How the desert looks in each scenario. Dust, haze and wind come from the backend values instead.
export const SCENARIOS = [
  { id: 'nominal', name: 'Nominal' },
  { id: 'heatwave', name: 'Heatwave' },
  { id: 'sandstorm', name: 'Sandstorm' },
  { id: 'dry_conditions', name: 'Dry conditions' },
  { id: 'high_efficiency', name: 'High efficiency' },
]

const NOMINAL = {
  sky: '#e8b98a',
  sun: '#ffe0b0',
  sunPower: 3,
  sandLow: '#b96a35',
  sandHigh: '#eab873',
  ground: '#c98048',
  cracks: 0,
  shimmer: 0,
}

const LOOKS = {
  nominal: NOMINAL,
  heatwave: {
    ...NOMINAL,
    sky: '#ffbd62',
    sun: '#ffc163',
    sunPower: 4,
    sandLow: '#cb6a26',
    sandHigh: '#fbc061',
    ground: '#dc8a3c',
    shimmer: 1,
  },
  sandstorm: {
    ...NOMINAL,
    sky: '#c8935c',
    sun: '#eab173',
    sunPower: 1.9,
    sandLow: '#a9642f',
    sandHigh: '#d9a262',
    ground: '#b67842',
  },
  dry_conditions: {
    ...NOMINAL,
    sky: '#dccdb4',
    sun: '#fff0da',
    sandLow: '#a58565',
    sandHigh: '#dac4a2',
    ground: '#b99a78',
    cracks: 1,
  },
  high_efficiency: { ...NOMINAL, sky: '#ecd0b0', sun: '#fff0d6', sunPower: 3.4 },
}

export const lookFor = (scenario) => LOOKS[scenario] || NOMINAL
export const scenarioName = (id) => SCENARIOS.find((s) => s.id === id)?.name || id
