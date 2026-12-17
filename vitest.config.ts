import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    include: ['tests/app/**/*.test.ts'],
    setupFiles: ['tests/app/setup.ts'],
    environment: 'node',
    testTimeout: 10000,
    restoreMocks: false,
  },
});
