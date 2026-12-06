/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        'bg-base': '#030B18',
        'bg-panel': '#0A1424',
        'bg-panel2': '#0D1B2E',
        'bg-sidebar': '#050D1C',
        tline: '#16283F',
        'tline-hover': '#1E3A5C',
        accent: '#22D3EE',
        accent2: '#2563EB',
        teal: '#14B8A6',
        sev: {
          critical: '#EF4444',
          high: '#F97316',
          medium: '#F59E0B',
          low: '#22C55E',
          info: '#64748B',
        },
        success: '#22C55E',
        warning: '#F59E0B',
        danger: '#EF4444',
        'text-primary': '#E6EDF7',
        'text-secondary': '#8CA3C3',
        'text-muted': '#5A7195',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      borderRadius: {
        xl: '12px',
      },
      boxShadow: {
        panel: '0 8px 30px rgba(0,0,0,.35)',
        glow: '0 0 18px rgba(34,211,238,.28)',
        'glow-soft': '0 0 10px rgba(34,211,238,.18)',
      },
      keyframes: {
        'pulse-ring': {
          '0%': { transform: 'scale(1)', opacity: '0.8' },
          '100%': { transform: 'scale(1.9)', opacity: '0' },
        },
        'spin-slow': {
          to: { transform: 'rotate(360deg)' },
        },
      },
      animation: {
        'pulse-ring': 'pulse-ring 1.8s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'spin-slow': 'spin-slow 2.4s linear infinite',
      },
    },
  },
  plugins: [],
};
