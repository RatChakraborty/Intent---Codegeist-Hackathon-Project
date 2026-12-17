// In-memory @forge/kvs. Supports get/set/delete and the key query builder with
// BEGINS_WITH and cursors. Pages are small on purpose so callers must follow the cursor.
import { state } from './state';

const clone = (v: any) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));

function beginsWith(value: string | number) {
  return { condition: 'BEGINS_WITH', values: [value] };
}
function unsupported(name: string) {
  return () => {
    throw new Error(`kvs mock: WhereConditions.${name} not supported`);
  };
}

export const WhereConditions = {
  beginsWith,
  between: unsupported('between'),
  equalTo: unsupported('equalTo'),
  greaterThan: unsupported('greaterThan'),
  greaterThanEqualTo: unsupported('greaterThanEqualTo'),
  lessThan: unsupported('lessThan'),
  lessThanEqualTo: unsupported('lessThanEqualTo'),
};
export const FilterConditions = WhereConditions;

class QueryBuilder {
  private prefix: string | undefined;
  private after: string | undefined;
  private max = 10;
  where(property: string, clause: { condition: string; values: any[] }) {
    if (property !== 'key' || clause?.condition !== 'BEGINS_WITH') {
      throw new Error('kvs mock: only where("key", beginsWith(...)) is supported');
    }
    this.prefix = String(clause.values[0]);
    return this;
  }
  cursor(c: string) {
    this.after = c;
    return this;
  }
  limit(n: number) {
    this.max = n;
    return this;
  }
  private page() {
    const keys = [...state.kvs.keys()]
      .filter((k) => this.prefix === undefined || k.startsWith(this.prefix))
      .sort();
    let start = 0;
    if (this.after !== undefined) {
      const idx = keys.indexOf(this.after);
      if (idx < 0) throw new Error('kvs mock: unknown cursor');
      start = idx + 1;
    }
    const size = Math.min(this.max, state.kvsPageSize);
    const slice = keys.slice(start, start + size);
    const more = start + size < keys.length;
    return { slice, nextCursor: more && slice.length ? slice[slice.length - 1] : undefined };
  }
  async getMany() {
    const { slice, nextCursor } = this.page();
    return {
      results: slice.map((key) => ({ key, value: clone(state.kvs.get(key)) })),
      nextCursor,
    };
  }
  async getOne() {
    const { slice } = this.page();
    return slice.length ? { key: slice[0], value: clone(state.kvs.get(slice[0])) } : undefined;
  }
}

export const kvs = {
  async get(key: string) {
    return clone(state.kvs.get(key));
  },
  async set(key: string, value: any) {
    state.kvsWrites.push(key);
    state.kvs.set(key, clone(value));
  },
  async delete(key: string) {
    state.kvsWrites.push(key);
    state.kvs.delete(key);
  },
  query() {
    return new QueryBuilder();
  },
  async getSecret(): Promise<never> {
    throw new Error('kvs mock: secrets not supported');
  },
  async setSecret(): Promise<never> {
    throw new Error('kvs mock: secrets not supported');
  },
  async deleteSecret(): Promise<never> {
    throw new Error('kvs mock: secrets not supported');
  },
  entity() {
    throw new Error('kvs mock: entities not supported');
  },
  transact() {
    throw new Error('kvs mock: transactions not supported');
  },
};

export default kvs;
