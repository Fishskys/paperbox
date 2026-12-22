import { theme, type ThemeConfig } from "antd";
import { useEffect, useState } from "react";

const root = document.documentElement;
const system = matchMedia("(prefers-color-scheme: dark)");

// Ant derives palettes from concrete values, not CSS variable expressions.
function apply(appearance: string) {
  const dark = appearance === "system" ? system.matches : appearance === "dark";
  root.dataset.appearance = appearance;
  root.dataset.theme = dark ? "dark" : "light";
  const style = getComputedStyle(root);
  const token = (name: string) => style.getPropertyValue(`--${name}`).trim();
  const accent = token("accent"), muted = token("muted");
  const medium = Number(token("medium"));
  const field = { colorBgContainer: token("control-bg") };
  const status = { colorSuccess: token("success"), colorError: token("danger"),
    colorWarning: token("warning"), colorInfo: token("info") };
  const config: ThemeConfig = {
    algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: {
      // Checkmarks, active tabs and keyboard focus use separate stroke widths.
      lineWidth: 0, lineWidthBold: 2, lineWidthFocus: 2,
      colorPrimary: accent, colorLink: accent, colorPrimaryText: accent,
      colorInfo: accent, colorInfoBg: token("surface"), colorInfoBorder: token("border"),
      colorLinkHover: token("accent-hover"), colorLinkActive: token("accent-active"),
      colorPrimaryBg: token("selected"), colorPrimaryBgHover: token("hover"),
      colorPrimaryBorder: token("control-border"), colorPrimaryBorderHover: token("accent-hover"),
      controlOutline: token("border"), controlItemBgActiveHover: token("selected"),
      colorPrimaryHover: token("accent-hover"), colorPrimaryActive: token("accent-active"),
      colorPrimaryTextHover: token("accent-hover"), colorPrimaryTextActive: token("accent-active"),
      colorText: token("text"), colorTextSecondary: token("secondary"), colorTextTertiary: muted,
      colorTextQuaternary: muted, colorTextPlaceholder: muted, colorTextDisabled: token("disabled"),
      colorBorder: token("control-border"), colorBorderSecondary: token("border"),
      colorBgContainer: token("surface"), colorBgElevated: token("elevated"), colorBgLayout: token("bg"),
      colorBgMask: token("overlay"), colorTextLightSolid: token("on-accent"),
      controlItemBgHover: token("hover"), controlItemBgActive: token("selected"),
      colorSuccessText: status.colorSuccess, colorWarningText: status.colorWarning,
      colorErrorText: status.colorError, colorInfoText: status.colorInfo,
      borderRadius: parseFloat(token("radius")), borderRadiusSM: parseFloat(token("radius-sm")),
      borderRadiusLG: parseFloat(token("radius-lg")), fontWeightStrong: Number(token("semibold")),
      fontFamily: token("font"), fontFamilyCode: token("mono"),
    },
    components: {
      Tag: status, Tooltip: { colorTextLightSolid: token("tooltip-text") },
      Button: { fontWeight: medium, primaryShadow: "none", defaultShadow: "none", dangerShadow: "none",
        defaultBg: token("control-bg"), defaultHoverBg: token("control-hover"), defaultActiveBg: token("selected") },
      Input: field, InputNumber: field,
      Checkbox: { colorBgContainer: token("control-border"), colorWhite: token("on-accent") },
      Radio: { buttonBg: token("control-bg"), buttonCheckedBg: token("selected") },
      Switch: { colorTextQuaternary: token("switch-off"), colorTextTertiary: token("switch-off-hover"), handleBg: token("on-accent") },
      Segmented: { itemSelectedBg: accent, itemSelectedColor: token("on-accent"), trackBg: token("hover") },
      Select: { ...field, optionSelectedBg: token("selected"), optionSelectedColor: token("text") },
      Table: { headerBg: token("control-bg"), headerColor: token("text"), headerSplitColor: "transparent", rowHoverBg: token("hover"), cellPaddingBlock: 12 },
    },
  };
  return { appearance, config };
}

const initial = apply(root.dataset.appearance || "system");
export function useAppearance() {
  const [state, set] = useState(initial);
  useEffect(() => {
    if (state.appearance !== "system") return;
    const update = () => set(apply("system"));
    system.addEventListener("change", update);
    return () => system.removeEventListener("change", update);
  }, [state.appearance]);
  function change(value: string) {
    try { localStorage.setItem("paperbox:theme", value); } catch { /* Session only. */ }
    set(apply(value));
  }
  return { ...state, change };
}
