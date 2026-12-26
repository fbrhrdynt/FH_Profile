// Minimal React types, used because @types/react could not be installed here.
// It keeps our own code strictly typed. Delete this file once @types/react and
// @types/react-dom are dependencies.

declare namespace JSX {
  type Element = any;
  interface ElementChildrenAttribute {
    children: unknown;
  }
  interface IntrinsicAttributes {
    key?: string | number;
  }
  interface DomProps {
    [prop: string]: any;
    onChange?: (event: any) => void;
    onClick?: (event: any) => void;
    onSubmit?: (event: any) => void;
    onScroll?: (event: any) => void;
    onKeyDown?: (event: any) => void;
    onCancel?: (event: any) => void;
  }
  interface IntrinsicElements {
    [tag: string]: DomProps;
  }
}

declare module "react" {
  export function useState<T>(initial: T | (() => T)): [T, (next: T | ((previous: T) => T)) => void];
  export function useEffect(effect: () => void | (() => void), deps?: readonly unknown[]): void;
  export function useLayoutEffect(effect: () => void | (() => void), deps?: readonly unknown[]): void;
  export function useRef<T>(initial: T): { current: T };
  export function useId(): string;
  export function useSyncExternalStore<T>(subscribe: (onChange: () => void) => () => void, snapshot: () => T): T;
}

declare module "react/jsx-runtime" {
  export const jsx: any;
  export const jsxs: any;
  export const Fragment: any;
}

declare module "react-dom/client" {
  export function createRoot(container: Element): { render(node: unknown): void };
}

declare module "react-dom" {
  export function flushSync(update: () => void): void;
}
