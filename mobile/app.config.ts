import type { ConfigContext, ExpoConfig } from "expo/config";

export default function config({ config }: ConfigContext): Partial<ExpoConfig> {
  if (process.env.RAITHUVOICE_ANDROID_PREVIEW !== "1") return config;
  return {
    ...config,
    name: "RaithuVoice Preview",
    android: { ...config.android, package: "app.raithuvoice.mobile.preview" },
  };
}
