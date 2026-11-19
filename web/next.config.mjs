const config = {
  reactStrictMode: true,
  webpack: (c) => {
    c.resolve.fallback = { ...c.resolve.fallback, "pino-pretty": false, "@react-native-async-storage/async-storage": false };
    return c;
  },
};

export default config;
