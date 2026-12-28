import { cp, mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
const root=fileURLToPath(new URL('../',import.meta.url))
const dest=join(root,'public','ocr')
await mkdir(dest,{recursive:true})
const archivos=[
  ['tesseract.js/dist/worker.min.js','worker.min.js'],
  ['tesseract.js-core/tesseract-core-lstm.wasm.js','tesseract-core-lstm.wasm.js'],
  ['tesseract.js-core/tesseract-core-lstm.wasm','tesseract-core-lstm.wasm'],
  ['@tesseract.js-data/spa/4.0.0_best_int/spa.traineddata.gz','spa.traineddata.gz'],
  ['tesseract.js/LICENSE.md','Tesseract-LICENSE.txt'],
  ['tesseract.js-core/LICENSE','Tesseract-Core-LICENSE.txt'],
]
for(const [orig,nombre] of archivos) await cp(join(root,'node_modules',orig),join(dest,nombre))
