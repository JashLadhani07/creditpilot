export default { server: { proxy: { '/api': 'http://localhost:8000' } }, esbuild: { jsx: 'automatic' } }
