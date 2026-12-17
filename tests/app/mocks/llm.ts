import { state } from './state';

export const chat = (...args: any[]) => state.chat(...args);
export const stream = async () => {
  throw new Error('stream not supported in tests');
};
export const list = async () => ({ models: [] });
export default { chat, stream, list };
