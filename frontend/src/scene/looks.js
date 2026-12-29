// How the desert looks in each scenario. Dust, haze and wind come from the backend values instead.
export const SCENARIOS = [
  { id: 'nominal', name: 'Nominal' },
  { id: 'heatwave', name: 'Heatwave' },
  { id: 'sandstorm', name: 'Sandstorm' },
  { id: 'dry_conditions', name: 'Dry conditions' },
  { id: 'high_efficiency', name: 'High efficiency' },
]

const NOMINAL = {
  sky: '#eea679',
  zenith: '#6d4d80',
  sun: '#ffc48a',
  sunPower: 3.6,
  sandLow: '#b96a35',
  sandHigh: '#eab873',
  cracks: 0,
  shimmer: 0,
}

const LOOKS = {
  nominal: NOMINAL,
  heatwave: {
    ...NOMINAL,
    sky: '#ffae55',
    zenith: '#b5533c',
    sun: '#ffc163',
    sunPower: 4.4,
    sandLow: '#cb6a26',
    sandHigh: '#fbc061',
    shimmer: 1,
  },
  sandstorm: {
    ...NOMINAL,
    sky: '#c8935c',
    zenith: '#8a5d47',
    sun: '#eab173',
    sunPower: 2.4,
    sandLow: '#a9642f',
    sandHigh: '#d9a262',
  },
  dry_conditions: {
    ...NOMINAL,
    sky: '#e3c0a4',
    zenith: '#8d7d99',
    sun: '#ffdcb8',
    sandLow: '#a58565',
    sandHigh: '#dac4a2',
    cracks: 1,
  },
  high_efficiency: { ...NOMINAL, sky: '#f3b795', zenith: '#5f5a96', sun: '#ffd2a0', sunPower: 4 },
}

export const lookFor = (scenario) => LOOKS[scenario] || NOMINAL
export const scenarioName = (id) => SCENARIOS.find((s) => s.id === id)?.name || id
