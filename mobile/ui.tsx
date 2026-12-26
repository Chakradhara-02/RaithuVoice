import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

export const forest = "#253e2e";
const muted = "#536556";
const cream = "#f6f5ed";

export function Action({ label, onPress, disabled, secondary }: {
  label: string; onPress: () => void; disabled?: boolean; secondary?: boolean;
}) {
  return <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }}
    disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.button, secondary && styles.outline, (pressed || disabled) && styles.dim]}>
    <Text style={[styles.buttonText, secondary && styles.outlineText]}>{label}</Text>
  </Pressable>;
}

export function Card({ title, children }: { title: string; children: ReactNode }) {
  return <View style={styles.card}><Text accessibilityRole="header" style={styles.cardTitle}>{title}</Text>{children}</View>;
}

export function Field({ label, ...props }: React.ComponentProps<typeof TextInput> & { label: string }) {
  return <View style={styles.field}><Text style={styles.label}>{label}</Text><TextInput
    accessibilityLabel={label} placeholderTextColor={muted} style={styles.input} {...props} /></View>;
}

export const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: cream },
  content: { padding: 20, gap: 16, width: "100%", maxWidth: 680, alignSelf: "center" },
  header: { paddingVertical: 12, gap: 4 },
  kicker: { color: muted, fontWeight: "700", fontSize: 12, letterSpacing: 1.3 },
  title: { color: forest, fontSize: 36, fontWeight: "800" },
  intro: { color: muted, fontSize: 16, lineHeight: 24 },
  card: { gap: 12, backgroundColor: "#fffef9", borderRadius: 18, borderWidth: 1, borderColor: "#e2e5d7", padding: 17 },
  cardTitle: { fontSize: 21, fontWeight: "700", color: forest },
  label: { color: forest, fontWeight: "600", fontSize: 15 },
  copy: { color: muted, fontSize: 15, lineHeight: 22 },
  button: { paddingHorizontal: 14, paddingVertical: 10, minHeight: 46, justifyContent: "center", borderRadius: 11, backgroundColor: forest },
  buttonText: { color: "#fffef9", fontWeight: "700", fontSize: 15 },
  outline: { backgroundColor: "#e6eddf", borderColor: "#d3dfca", borderWidth: 1 },
  outlineText: { color: forest },
  dim: { opacity: 0.62 },
  row: { flexDirection: "row", gap: 8, flexWrap: "wrap" },
  total: { color: forest, fontSize: 32, fontWeight: "800" },
  field: { gap: 6 },
  input: { backgroundColor: cream, padding: 12, minHeight: 48, borderRadius: 10, color: forest, fontSize: 16 },
  expense: { gap: 3, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: "#e2e5d7" },
  error: { backgroundColor: "#f5e4d9", color: "#772e24", padding: 12, borderRadius: 9, fontSize: 15 },
});
