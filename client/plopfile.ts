import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';

import type { ActionType, NodePlopAPI } from 'plop';
import { format, resolveConfig } from 'prettier';

const SLICE_LAYERS = ['entities', 'features', 'widgets', 'pages'] as const;
type SliceLayer = (typeof SLICE_LAYERS)[number];
const TEST_FILE = /\.test\.tsx?$/;
const KEBAB_CASE = /^[a-z][a-z0-9]*(-[a-z0-9]+)*$/;

const validateName = (value: string): true | string =>
  KEBAB_CASE.test(value) || 'Use kebab-case, for example `create-review`';

const add = (path: string, templateFile: string): ActionType => ({
  type: 'add',
  path,
  templateFile,
});

// Files each layer starts with, relative to the slice; `{{component}}` is the UI component file.
// Tests go to the same path under `tests/unit`.
const LAYER_FILES: Record<SliceLayer, readonly (readonly [string, string])[]> = {
  entities: [
    ['index.ts', 'plop/entity/index.ts.hbs'],
    ['model/{{name}}.ts', 'plop/entity/model.ts.hbs'],
    ['model/repository.ts', 'plop/entity/repository.ts.hbs'],
    ['model/repository-context.ts', 'plop/entity/repository-context.ts.hbs'],
    ['model/queries.ts', 'plop/entity/queries.ts.hbs'],
    ['model/queries.test.ts', 'plop/entity/queries.test.ts.hbs'],
    ['ui/{{component}}.tsx', 'plop/entity/card.tsx.hbs'],
    ['ui/{{component}}.test.tsx', 'plop/entity/card.test.tsx.hbs'],
  ],
  features: [
    ['index.ts', 'plop/feature/index.ts.hbs'],
    ['model/use-{{name}}.ts', 'plop/feature/use-action.ts.hbs'],
    ['ui/{{component}}.tsx', 'plop/feature/button.tsx.hbs'],
    ['ui/{{component}}.test.tsx', 'plop/feature/button.test.tsx.hbs'],
  ],
  widgets: [
    ['index.ts', 'plop/slice/index.ts.hbs'],
    ['ui/{{component}}.tsx', 'plop/slice/component.tsx.hbs'],
    ['ui/{{component}}.test.tsx', 'plop/slice/component.test.tsx.hbs'],
  ],
  pages: [
    ['index.ts', 'plop/slice/index.ts.hbs'],
    ['ui/{{component}}.tsx', 'plop/page/page.tsx.hbs'],
    ['ui/{{component}}.test.tsx', 'plop/page/page.test.tsx.hbs'],
  ],
};

const COMPONENT_SUFFIX: Record<SliceLayer, string> = {
  entities: '-card',
  features: '-button',
  widgets: '',
  pages: '-page',
};

const NEXT_STEPS: Record<SliceLayer, string> = {
  entities:
    'Next: shape the type and port, add an adapter in `api/` and a fake with a contract suite in `tests/support/<name>.ts`, wire it in `src/app/composition/`, then run `pnpm check`.',
  features:
    'Next: call an entity port in the mutation and invalidate its query keys, then run `pnpm check`.',
  widgets: 'Next: compose entities and features in the component, then run `pnpm check`.',
  pages:
    'Next: register the route in `src/app/router/router.tsx` with `head: title(...)` and a loader, then run `pnpm check`.',
};

/** Scaffolds FSD slices and shared UI components with their public API and tests. */
export default function plop(plop: NodePlopAPI): void {
  plop.setHelper('words', (value: string) => value.replaceAll('-', ' '));

  // Templates stay readable; generated files get the repository formatting.
  plop.setActionType('format', async (answers, config) => {
    const files = (config['files'] as string[]).map((file) =>
      resolve(plop.getDestBasePath(), plop.renderString(file, answers)),
    );
    for (const file of files) {
      const options = await resolveConfig(file);
      writeFileSync(file, await format(readFileSync(file, 'utf8'), { ...options, filepath: file }));
    }
    return `formatted ${String(files.length)} files`;
  });

  plop.setGenerator('slice', {
    description: 'Slice with a public API, layer-specific segments, and tests',
    prompts: [
      { type: 'list', name: 'layer', message: 'Layer', choices: [...SLICE_LAYERS] },
      { type: 'input', name: 'name', message: 'Slice name (kebab-case)', validate: validateName },
    ],
    actions: (answers = {}) => {
      const layer = answers['layer'] as SliceLayer;
      answers['component'] = `${String(answers['name'])}${COMPONENT_SUFFIX[layer]}`;
      answers['module'] =
        `@/${layer}/${String(answers['name'])}/ui/${String(answers['component'])}`;
      const files = [
        ...LAYER_FILES[layer].map(([path, template]) => [
          `${TEST_FILE.test(path) ? 'tests/unit' : 'src'}/{{layer}}/{{name}}/${path}`,
          template,
        ]),
        [
          'src/{{layer}}/{{name}}/ui/{{component}}.module.css',
          'plop/slice/component.module.css.hbs',
        ],
      ] as const;
      return [
        ...files.map(([path, template]) => add(path, template)),
        { type: 'format', files: files.map(([path]) => path) },
        NEXT_STEPS[layer],
      ];
    },
  });

  plop.setGenerator('shared-ui', {
    description: 'Shared UI component exported from @/shared/ui',
    prompts: [
      {
        type: 'input',
        name: 'name',
        message: 'Component name (kebab-case)',
        validate: validateName,
      },
    ],
    actions: (answers = {}) => {
      answers['component'] = String(answers['name']);
      answers['module'] = `@/shared/ui/${String(answers['name'])}/${String(answers['name'])}`;
      return [
        add('src/shared/ui/{{name}}/index.ts', 'plop/shared-ui/index.ts.hbs'),
        add('src/shared/ui/{{name}}/{{name}}.tsx', 'plop/slice/component.tsx.hbs'),
        add('src/shared/ui/{{name}}/{{name}}.module.css', 'plop/slice/component.module.css.hbs'),
        add('tests/unit/shared/ui/{{name}}/{{name}}.test.tsx', 'plop/slice/component.test.tsx.hbs'),
        {
          type: 'append',
          path: 'src/shared/ui/index.ts',
          separator: '',
          template: "export { {{pascalCase name}} } from './{{name}}';\n",
        },
        'Next: move the new export in src/shared/ui/index.ts into alphabetical order, then run `pnpm check`.',
      ];
    },
  });
}
