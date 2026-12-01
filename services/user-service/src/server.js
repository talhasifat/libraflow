import { PrismaClient } from '@prisma/client'
import { createApp } from './app.js'
import { config } from './config.js'
import { serve } from './http.js'

const settings = config()
const db = new PrismaClient()
const { app, logger } = createApp(db, settings)
serve(app, settings, logger, () => db.$disconnect())
