import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'

const root = fileURLToPath(new URL('../', import.meta.url))
const venvPython = resolve(root, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const python = process.env.LIBRAFLOW_PYTHON || (existsSync(venvPython) ? venvPython : 'python')
const jobs = [
  ['User Service', 'services/user-service', process.execPath, 'src/server.js'],
  ['Book Service', 'services/book-service', process.execPath, 'src/server.js'],
  ['Loan Service', 'services/loan-service', python, '-m', 'app.main'],
  ['Notification Service', 'services/notification-service', python, '-m', 'app.main'],
  ['Web frontend', 'frontend', process.execPath, 'node_modules/vite/bin/vite.js', '--strictPort'],
]
for (const [, directory] of jobs.slice(0, 4)) {
  if (!existsSync(resolve(root, directory, '.env'))) {
    throw new Error('Configure ' + directory + '/.env using the .env.example file.')
  }
}
if (!existsSync(resolve(root, 'frontend/node_modules/vite/bin/vite.js'))) {
  throw new Error('Install the frontend dependencies with npm ci --prefix frontend.')
}

const processes = new Set()
let closing = false
function stop(code) {
  if (closing) return
  closing = true
  process.exitCode = code
  for (const child of processes) child.kill('SIGTERM')
}
process.once('SIGINT', () => stop(0))
process.once('SIGTERM', () => stop(0))
for (const [name, directory, binary, ...args] of jobs) {
  const child = spawn(binary, args, { cwd: resolve(root, directory), stdio: 'inherit' })
  processes.add(child)
  child.once('error', error => {
    processes.delete(child)
    console.error(name + ' could not start (' + error.code + ').')
    stop(1)
  })
  child.once('exit', (code, signal) => {
    processes.delete(child)
    if (!closing) console.error(name + ' exited (' + (signal || code) + ').')
    stop(1)
  })
}
