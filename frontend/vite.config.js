import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

const target = (port, prefix) => ({
  target: 'http://127.0.0.1:' + port,
  rewrite: path => path.slice(prefix.length),
  proxyTimeout: 15000,
})
const proxy = {
  '/users-api': target(3001, '/users-api'),
  '/books-api': target(3002, '/books-api'),
  '/loans-api': target(3003, '/loans-api'),
  '/notifications-api': target(3004, '/notifications-api'),
}
export default defineConfig({
  plugins: [react(), tailwind()],
  server: { host: '127.0.0.1', port: 5173, proxy },
  preview: { host: '127.0.0.1', proxy },
})
