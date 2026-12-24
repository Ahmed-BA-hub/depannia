/** @type {import("next").NextConfig} */
const nextConfig = {
  output: "standalone", // the build gathers the server and only the packages it needs, for a small Docker image (session 7)
  eslint: { dirs: ["app", "components", "hooks"] }, // the folders to check: by default, Next.js leaves hooks/ out
  images: { unoptimized: true }, // turns off the image service: no photo here, and it has security holes in Next.js 14
};

export default nextConfig;
