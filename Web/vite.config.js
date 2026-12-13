import { resolve } from 'node:path';
import { defineConfig } from 'vite';
import basicSsl from '@vitejs/plugin-basic-ssl';

// mind-ar 1.2.5 imports `sRGBEncoding`, which three.js removed in r162. The site
// uses three 0.183 (required by model-viewer), so the import is replaced with the
// old constant value. MindAR only assigns it to `renderer.outputEncoding`, which
// three now ignores; colour output stays sRGB through `outputColorSpace` (default).
const MINDAR_FILE = /mind-ar[\\/]dist[\\/]mindar-image-three\.prod\.js$/;
const SRGB_IMPORT = /,\s*sRGBEncoding as (\w+)\s*,/;

function mindarThreeCompat() {
  return {
    name: 'liblib-mindar-three-compat',
    transform(code, id) {
      if (!MINDAR_FILE.test(id)) return null;
      const match = code.match(SRGB_IMPORT);
      if (!match) throw new Error('mind-ar changed: sRGBEncoding import not found, review vite.config.js');
      return { code: `const ${match[1]} = 3001;\n${code.replace(SRGB_IMPORT, ',')}`, map: null };
    },
  };
}

export default defineConfig({
  // Relative URLs so the site also works from a GitHub Pages subfolder.
  base: './',
  // Self-signed HTTPS for the dev server: phones open the camera only over HTTPS.
  plugins: [basicSsl(), mindarThreeCompat()],
  // The dev server pre-bundles mind-ar with Rolldown, outside the plugin list above.
  optimizeDeps: {
    rolldownOptions: { plugins: [mindarThreeCompat()] },
  },
  build: {
    rollupOptions: {
      input: {
        index: resolve(import.meta.dirname, 'index.html'),
        house: resolve(import.meta.dirname, 'house.html'),
        ar: resolve(import.meta.dirname, 'ar.html'),
      },
    },
  },
});
