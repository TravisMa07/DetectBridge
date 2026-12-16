import io.detectbridge.detection.Evaluator;
import io.detectbridge.detection.IntegrationOutputs;
import io.detectbridge.integration.Machine;
import io.detectbridge.linux.Assembler;
import io.detectbridge.linux.Boundary;
import io.detectbridge.linux.OpenSsh;
import io.detectbridge.transport.Json;
import io.detectbridge.windows.WindowsAdapter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.util.*;
import tools.jackson.databind.JsonNode;

/** Standalone source launcher against the exact measured integration artifact. */
class CapacityComponents {
  interface Operation { JsonNode run(int i) throws Exception; }

  static void time(String stage, Operation op, List<JsonNode> expected) throws Exception {
    var samples = new ArrayList<Long>();
    for (int i = 0; i < 110; i++) {
      long start = System.nanoTime();
      var result = op.run(i);
      long ns = System.nanoTime() - start;
      if (!Json.read(Json.bytes(result)).equals(expected.get(i % expected.size()))) throw new AssertionError(stage);
      if (i >= 10) samples.add(ns);
    }
    System.out.println(Json.MAPPER.writeValueAsString(Map.of("stage",stage,"ns",samples)));
  }

  static Boundary.Input input(JsonNode row) {
    var raw = row.get("raw");
    return new Boundary.Input(raw,row.get("context"),Machine.inline(raw));
  }

  static JsonNode assemble(JsonNode rows, JsonNode expected) throws Exception {
    var assembler = new Assembler(Clock.systemUTC(), Assembler.Limits.defaults());
    var docs = new ArrayList<JsonNode>();
    for (var row : rows) assembler.accept(input(row), (out,state) -> docs.addAll(out));
    if (docs.size()!=2) throw new AssertionError("audit outputs");
    var manifest = docs.stream().filter(d->d.has("manifest_id")).findFirst().orElseThrow();
    var ids = manifest.get("members").valueStream().map(m->m.get("record_id").asString()).sorted().toList();
    if (!Json.MAPPER.valueToTree(ids).equals(expected.get("member_ids"))) throw new AssertionError("membership");
    return docs.stream().filter(d->d.has("@timestamp")).findFirst().orElseThrow().at("/event/id");
  }

  static JsonNode read(String file) throws Exception { return Json.read(Files.readAllBytes(Path.of(file))); }

  public static void main(String[] args) throws Exception {
    var evaluator = new IntegrationOutputs(new Evaluator(Files.readAllBytes(Path.of(args[0]))));
    var cases = read(args[1]);
    var expected = read(args[2]);
    var win = cases.get("windows");
    var adapter = new WindowsAdapter();
    Operation parse = i -> adapter.adapt(win.get("raw"),Machine::inline,win.get("context")).event();
    var event = parse.run(0);
    time("Windows XML",parse,List.of(read(args[4])));
    time("Audit assembly",i->assemble(cases.get("complete"),cases.get("expected")), List.of(cases.at("/expected/event_id")));
    time("Windows evaluation",i->evaluator.process(event,null,win.get("context")).at("/tagged/counts"),List.of(expected.get("windows")));
    var auth = read(args[3]);
    Operation normalize = i -> OpenSsh.adapt(input(auth.get(i%2)));
    time("Recorded OpenSSH",i->normalize.run(i).at("/event/outcome"), List.of(Json.MAPPER.valueToTree("success"),Json.MAPPER.valueToTree("failure")));
    var prepared = List.of(normalize.run(0),normalize.run(1));
    time("Recorded evaluation",i->evaluator.process(prepared.get(i%2),null).at("/tagged/counts"),List.of(expected.get("auth_negative")));
  }
}
