import mongoose from 'mongoose'
import { createApp } from './app.js'
import { config } from './config.js'
import { serve } from './http.js'
import { Book, connect } from './model.js'

const settings = config()
await connect(settings.mongoUri)
await Book.init()
const { app, logger } = createApp(Book, settings, () => mongoose.connection.db.command({ ping: 1 }))
serve(app, settings, logger, () => mongoose.disconnect())
