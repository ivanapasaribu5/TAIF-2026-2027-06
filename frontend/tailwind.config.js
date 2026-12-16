/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      colors: {
        bg: '#F7F8FA',
        surface: '#FFFFFF',
        primary: '#233B59',
        teal: '#39877F',
        softblue: '#7198BB',
        border: '#E7EBF0',
        heading: '#263445',
        muted: '#788596',
        success: '#39866D',
        warning: '#C18B43',
        danger: '#C45E5E',
      },
    },
  },
  plugins: [],
};
