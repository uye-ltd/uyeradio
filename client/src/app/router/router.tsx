import { createRootRouteWithContext, createRoute, createRouter } from '@tanstack/react-router';
import type { RouterHistory } from '@tanstack/react-router';

import { channelQueries } from '@/entities/channel';
import { APP_NAME } from '@/shared/config';
import { Spinner } from '@/shared/ui';

import type { AppDependencies } from '../composition/dependencies';
import { RootLayout } from '../layouts/root-layout';
import { RouteError } from '../layouts/route-error';

import { ChannelRoute } from './channel-route';
import { FrameRoute } from './frame-route-component';
import { HomeRoute, NotFoundRoute, WelcomeRoute } from './pages';
import { ProfileEditRoute, ProfileRoute } from './profile-routes';

/** `head` option that sets the document title; the deepest matched route wins. */
const title = (page?: string) => () => ({
  meta: [{ title: page === undefined ? APP_NAME : `${page} · ${APP_NAME}` }],
});

/** Values available to route loaders and `beforeLoad`: the application dependencies. */
export type RouterContext = AppDependencies;

const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: RootLayout,
  errorComponent: RouteError,
  // Shown for `notFound()` thrown by loaders; unknown URLs match `notFoundRoute` below.
  notFoundComponent: NotFoundRoute,
  head: title(),
});

const welcomeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: WelcomeRoute,
});

// Pages with the channel menu and the footer.
const frameRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: 'frame',
  component: FrameRoute,
});

const homeRoute = createRoute({
  getParentRoute: () => frameRoute,
  path: '/home',
  component: HomeRoute,
});

const channelRoute = createRoute({
  getParentRoute: () => frameRoute,
  path: '/channel/$channelId',
  head: ({ params }) => title(`CHANNEL ${params.channelId}`)(),
  // The channel's colour should be known before the page is drawn; errors are shown as a notice.
  loader: ({ context }) =>
    context.queryClient
      .query(channelQueries.list(context.channelRepository))
      .catch(() => undefined),
  component: ChannelRoute,
});

const profileRoute = createRoute({
  getParentRoute: () => frameRoute,
  path: '/user/$username',
  head: ({ params }) => title(`@${params.username}`)(),
  component: ProfileRoute,
});

const profileEditRoute = createRoute({
  getParentRoute: () => frameRoute,
  path: '/profile_edit',
  head: title('Edit profile'),
  component: ProfileEditRoute,
});

const notFoundRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '$',
  head: title('Page not found'),
  component: NotFoundRoute,
});

const routeTree = rootRoute.addChildren([
  welcomeRoute,
  frameRoute.addChildren([homeRoute, channelRoute, profileRoute, profileEditRoute]),
  notFoundRoute,
]);

/** Creates the application router; tests pass a memory history. */
export function createAppRouter(context: RouterContext, history?: RouterHistory) {
  return createRouter({
    routeTree,
    context,
    defaultPreload: 'intent',
    defaultPendingComponent: () => <Spinner label="Loading page" />,
    scrollRestoration: true,
    ...(history === undefined ? {} : { history }),
  });
}

declare module '@tanstack/react-router' {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
