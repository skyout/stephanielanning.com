// Cloudflare serves the files in dist/ first. Anything else (an address that doesn't exist) lands here
// and is sent to the card on the home page.
export default {
  fetch(request) {
    return Response.redirect(new URL('/', request.url), 302);
  },
};
