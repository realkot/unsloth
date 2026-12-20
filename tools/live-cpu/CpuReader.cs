using System;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Diagnostics;
using System.Linq;
using System.Threading;
using LibreHardwareMonitor.Hardware;
class CpuReader {
 static string folder=AppDomain.CurrentDomain.BaseDirectory;
 static void Main(){
  var pc=new Computer{IsCpuEnabled=true};
  try{
   using(var map=MemoryMappedFile.CreateNew(@"Local\UnslothLhmCpuV1",16))
   using(var view=map.CreateViewAccessor()){
    pc.Open();
    var cpu=pc.Hardware.First(c=>c.HardwareType==HardwareType.Cpu);
    cpu.Update();
    var temps=cpu.Sensors.Where(s=>s.SensorType==SensorType.Temperature).ToList();
    var pkg=temps.First(s=>s.Name.Contains("Tctl/Tdie")||s.Name=="CPU Package"||s.Name=="Core (Tdie)");
    int idle=0;
    while(idle<45 && !File.Exists(Path.Combine(folder,"stop.flag"))){
     idle=Process.GetProcessesByName("unsloth-studio").Length>0?0:idle+1;
     cpu.Update();
     if(pkg.Value.HasValue){view.Write(8,(double)pkg.Value.Value);view.Write(0,DateTimeOffset.UtcNow.ToUnixTimeSeconds());}
     Thread.Sleep(2000);
    }
   }
  }catch(Exception){Environment.ExitCode=1;}
  finally{pc.Close();}
 }
}
