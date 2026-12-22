import { defineConfig } from 'vite'
import { cpSync } from 'node:fs'
import { join } from 'node:path'

export default defineConfig({
  build: { emptyOutDir:false },
  plugins:[{
    name:'bundle-local-pdf-resources',
    writeBundle(options) {
      for (const folder of ['cmaps','standard_fonts','wasm','iccs']) {
        cpSync(join('node_modules/pdfjs-dist',folder),join(options.dir!, 'pdf',folder),{recursive:true})
      }
    }
  }]
})
