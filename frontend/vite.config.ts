import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
const localApi = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    // Used when VITE_API_URL is empty so `npm run dev` can talk to a local API.
    proxy: {
      "/login": localApi,
      "/callback": localApi,
      "/profile": localApi,
      "/top-artists": localApi,
      "/top-tracks": localApi,
      "/genre-breakdown": localApi,
      "/listening-summary": localApi,
      "/api/discovery-map": localApi,
    },
  },
})
