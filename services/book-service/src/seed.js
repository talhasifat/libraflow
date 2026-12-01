import 'dotenv/config'
import mongoose from 'mongoose'
import { Book, connect } from './model.js'

const books = [
  ['9781960000015', 'The Atlas of Quiet Places', 'Elena Brooks', 'Fiction', 2024, 5, 'A cartographer inherits a notebook of places that appear on no map. Her journey leads to a small coastal town, and the stories its residents have spent years protecting.'],
  ['9781960000022', 'Field Notes from the Moon', 'Aria Bell', 'Science', 2023, 3, 'An illustrated guide to the lunar landscape, from the craters visible with binoculars to the geology beneath the Sea of Tranquility.'],
  ['9781960000039', 'The House on Linden Street', 'June Ellis', 'Mystery', 2025, 4, 'When a letter surfaces inside a piano bench, two sisters return to their childhood home and uncover the reason their family left.'],
  ['9781960000046', 'Ways of Paying Attention', 'Samir Vale', 'Essays', 2024, 6, 'Short essays on taking walks, reading slowly, and learning to give the ordinary world a closer look.'],
  ['9781960000053', 'Tomorrow’s Forest', 'Mara Bennett', 'Nature', 2022, 2, 'A naturalist follows the life of a young woodland to understand how forests recover and what people can do to help.'],
  ['9781960000060', 'A Brief History of Night', 'Theo Lin', 'History', 2023, 0, 'A social history of darkness, tracing how people worked, traveled, and told stories after sunset before electric light.'],
  ['9781960000077', 'Letters from the Orchard', 'Nina Farrow', 'Fiction', 2025, 3, 'In letters that cross three generations, a family of orchard keepers grapples with the land they love and the futures they imagine.'],
  ['9781960000084', 'An Island of Small Things', 'Iris Holden', 'Nature', 2021, 3, 'A year spent observing the birds, insects, and tidal pools of an island on the edge of the North Atlantic.'],
]
const uri = process.env.MONGODB_URI
if (!uri || uri.includes('REPLACE_')) throw new Error('Configure MONGODB_URI')
await connect(uri)
try {
  await Book.init()
  const result = await Book.bulkWrite(books.map(([isbn, title, author, category, publication_year, copies, description]) => ({
    updateOne: {
      filter: { isbn },
      update: { $setOnInsert: {
        isbn, title, authors: [author], category, publication_year, description,
        publisher: 'LibraFlow Press', total_copies: copies, available_copies: copies,
        created_at: new Date(), updated_at: new Date(),
      } },
      timestamps: false,
      upsert: true,
    },
  })))
  console.log('Added ' + result.upsertedCount + ' fictional catalog books.')
} finally {
  await mongoose.disconnect()
}
