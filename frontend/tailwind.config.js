/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#070B14',
        surface: '#0D1322',
        elevated: '#131B2E',
        borderSubtle: '#1F2A44',
        borderStrong: '#2E3D5E',
        accentBlue: '#3B82F6',
        accentBlueHover: '#2563EB',
        accentViolet: '#8B5CF6',
        textPrimary: '#F1F5F9',
        textSecondary: '#94A3B8',
        textMuted: '#64748B',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 0 1px rgba(59,130,246,0.2), 0 8px 32px rgba(7,11,20,0.6)',
      },
    },
  },
  plugins: [],
};
