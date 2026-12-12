import type { AskJson } from '../core/types';

/**
 * Calls a Forge LLM and forces exactly one tool call, returning the tool arguments.
 * Never logs prompt or ticket text: only model name, timing and token usage.
 */
const isToolChoiceRejection = (err: any) =>
  err?.status === 400 && /tool_choice/i.test(`${err?.message ?? ''} ${JSON.stringify(err?.context ?? '')}`);

export const askForJson: AskJson = async (model, system, user, name, schema) => {
  const started = Date.now();
  const tools = [
    {
      type: 'function' as const,
      function: { name, description: `Report the result with ${name}.`, parameters: schema as Record<string, unknown> },
    },
  ];
  // Loaded on first use: @forge/llm needs the Forge runtime as soon as it is imported.
  const { chat } = await import('@forge/llm');
  const ask = (forced: boolean) =>
    chat({
      model,
      messages: [
        { role: 'system', content: forced ? system : `${system}\nRespond only by calling the ${name} tool.` },
        { role: 'user', content: user },
      ],
      max_completion_tokens: 1500,
      tools,
      tool_choice: forced ? { type: 'function', function: { name } } : 'auto',
    });
  let res;
  try {
    try {
      res = await ask(true);
    } catch (err: any) {
      // Some newer Claude models reject a forced tool_choice; ask again and steer from the prompt.
      if (!isToolChoiceRejection(err)) throw err;
      console.warn(`[llm] ${model} rejected forced tool_choice; retrying with auto`);
      res = await ask(false);
    }
  } catch (err: any) {
    console.error(
      `[llm] ${model} ${name} failed after ${Date.now() - started} ms: ${err?.message ?? err}`,
      err?.context?.responseText ?? '',
    );
    throw new Error(`The model call failed (${model}). ${err?.message ?? ''}`.trim());
  }
  const usage = res.usage ?? {};
  console.log(
    `[llm] ${model} ${name} ${Date.now() - started} ms, tokens in=${usage.input_tokens ?? '?'} out=${usage.output_tokens ?? '?'}`,
  );
  const call = res.choices?.[0]?.message?.tool_calls?.[0];
  if (!call || !call.function) {
    throw new Error(`The model (${model}) returned no ${name} tool call.`);
  }
  const args: unknown = call.function.arguments;
  if (typeof args === 'string') {
    try {
      return JSON.parse(args);
    } catch {
      throw new Error(`The model (${model}) returned tool arguments that are not valid JSON.`);
    }
  }
  return args;
};
