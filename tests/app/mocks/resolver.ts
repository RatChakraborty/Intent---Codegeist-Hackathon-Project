// @forge/resolver mock: define() records into a shared registry.
import { state } from './state';

export default class Resolver {
  private own = new Map<string, any>();
  define(key: string, fn: any) {
    this.own.set(key, fn);
    state.resolvers.set(key, fn);
    return this;
  }
  getDefinitions() {
    const own = this.own;
    return async (invocation: any) => {
      const fn = own.get(invocation?.call?.functionKey);
      if (!fn) throw new Error('no resolver ' + invocation?.call?.functionKey);
      return fn({ payload: invocation.call.payload, context: invocation.context });
    };
  }
}
export { Resolver };
