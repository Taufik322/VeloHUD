using System;
using System.Collections.Generic;
using LibreHardwareMonitor.Hardware;

namespace VeloHudFanCtl
{
    class Program
    {
        static int Main(string[] args)
        {
            string cmd = (args.Length > 0 ? args[0] : "probe").Trim().ToLowerInvariant();
            string arg = (args.Length > 1 ? args[1] : "").Trim().ToLowerInvariant();

            Computer comp = new Computer
            {
                IsMotherboardEnabled = true,
                IsControllerEnabled = true,
                IsCpuEnabled = false,
                IsGpuEnabled = false,
                IsMemoryEnabled = false,
                IsNetworkEnabled = false,
                IsStorageEnabled = false
            };

            try
            {
                comp.Open();
                List<ISensor> controls = new List<ISensor>();
                List<ISensor> fans = new List<ISensor>();

                foreach (IHardware hw in comp.Hardware)
                {
                    hw.Update();
                    CollectSensors(hw, controls, fans);
                    foreach (IHardware sub in hw.SubHardware)
                    {
                        sub.Update();
                        CollectSensors(sub, controls, fans);
                    }
                }

                if (cmd == "probe")
                {
                    Console.WriteLine("CONTROLS=" + controls.Count + " FANS=" + fans.Count);
                    foreach (ISensor s in controls)
                        Console.WriteLine("CTRL | " + s.Identifier + " | " + s.Name + " | val=" + (s.Value.HasValue ? s.Value.Value.ToString("0.0") + "%" : "null"));
                    foreach (ISensor s in fans)
                        Console.WriteLine("FAN  | " + s.Identifier + " | " + s.Name + " | rpm=" + (s.Value.HasValue ? s.Value.Value.ToString("0") : "null"));
                    return 0;
                }

                if (cmd == "set")
                {
                    if (controls.Count == 0)
                    {
                        Console.WriteLine("ERR: No motherboard fan controls found (check PawnIO driver & Admin)");
                        return 2;
                    }

                    bool isAuto = (arg == "silent" || arg == "auto" || arg == "default");
                    float pct = 55f;
                    if (arg == "turbo") pct = 90f;
                    else if (arg == "balanced") pct = 55f;
                    else if (!isAuto)
                    {
                        float parsed;
                        if (float.TryParse(arg, out parsed))
                            pct = Math.Max(20f, Math.Min(100f, parsed));
                    }

                    int applied = 0;
                    foreach (ISensor s in controls)
                    {
                        if (s.Control == null) continue;
                        try
                        {
                            if (isAuto) s.Control.SetDefault();
                            else s.Control.SetSoftware(pct);
                            applied++;
                        }
                        catch { }
                    }
                    Console.WriteLine(applied > 0
                        ? ("OK: " + applied + " fan(s) -> " + (isAuto ? "Auto/BIOS" : (pct.ToString("0") + "%")))
                        : "ERR: Failed to write fan controls");
                    return applied > 0 ? 0 : 3;
                }

                Console.WriteLine("Usage: cpu_fan_ctl.exe probe | set <silent|balanced|turbo|0..100>");
                return 1;
            }
            catch (Exception ex)
            {
                Console.WriteLine("ERR: " + ex.Message);
                return 4;
            }
            finally
            {
                try { comp.Close(); } catch { }
            }
        }

        static void CollectSensors(IHardware hw, List<ISensor> controls, List<ISensor> fans)
        {
            foreach (ISensor s in hw.Sensors)
            {
                if (s.SensorType == SensorType.Control && s.Control != null)
                    controls.Add(s);
                else if (s.SensorType == SensorType.Fan)
                    fans.Add(s);
            }
        }
    }
}
