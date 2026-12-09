package io.detectbridge.search;

import com.sun.net.httpserver.HttpServer;
import io.detectbridge.transport.Broker;
import io.detectbridge.transport.Json;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.KafkaException;
import org.apache.kafka.common.TopicPartition;
import tools.jackson.databind.JsonNode;

public final class Main {
  private static final ConcurrentHashMap<String, java.util.concurrent.atomic.LongAdder> COUNTERS =
      new ConcurrentHashMap<>();
  private static final AtomicReference<String> STATE = new AtomicReference<>("STARTING");
  private static final AtomicReference<String> REASON = new AtomicReference<>("none");
  private static final AtomicLong BLOCKED_SINCE = new AtomicLong();
  private static final AtomicLong LAG_AT = new AtomicLong();
  private static final ConcurrentHashMap<String, Long> LAG = new ConcurrentHashMap<>();

  static void state(String value) {
    STATE.set(STOP_REQUESTED.get() ? "STOPPING" : value);
    if (value.equals("BACKPRESSURED")) BLOCKED_SINCE.compareAndSet(0, System.nanoTime());
    else BLOCKED_SINCE.set(0);
  }

  static void lag(KafkaConsumer<byte[], byte[]> consumer) {
    long now = System.nanoTime();
    if (LAG_AT.get() != 0 && now - LAG_AT.get() < 5_000_000_000L) return;
    var parts = consumer.assignment();
    if (parts.isEmpty()) return;
    try {
      var ends = consumer.endOffsets(parts, Duration.ofSeconds(2));
      var committed = consumer.committed(parts, Duration.ofSeconds(2));
      for (var part : parts) {
        var offset = committed.get(part);
        if (offset != null) LAG.put(part.topic(), Math.max(0, ends.get(part) - offset.offset()));
      }
      LAG_AT.set(System.nanoTime());
    } catch (org.apache.kafka.common.KafkaException ex) {
      LAG.clear();
      metric("lag_probe_failures", 1);
      LAG_AT.set(System.nanoTime());
    }
  }

  private static final AtomicBoolean RUNNING = new AtomicBoolean(true);
  private static final AtomicBoolean STOP_REQUESTED = new AtomicBoolean();
  private static final AtomicLong STOP_DEADLINE = new AtomicLong();

  static void metric(String name, long value) {
    COUNTERS.computeIfAbsent(name, k -> new java.util.concurrent.atomic.LongAdder()).add(value);
  }

  static Map<String, Object> health() {
    var result = new TreeMap<String, Object>();
    result.put("state", STATE.get());
    result.put("category", REASON.get());
    var metrics = new TreeMap<String, Long>();
    COUNTERS.forEach((k, v) -> metrics.put(k, v.sum()));
    result.put("counters", metrics);
    return result;
  }

  static HttpServer server() throws Exception {
    var server = HttpServer.create(new InetSocketAddress("0.0.0.0", 9250), 8);
    server.createContext(
        "/health",
        exchange -> {
          byte[] body = Json.bytes(health());
          exchange.getResponseHeaders().set("Content-Type", "application/json");
          exchange.sendResponseHeaders(STATE.get().equals("READY") ? 200 : 503, body.length);
          try (var out = exchange.getResponseBody()) {
            out.write(body);
          }
        });
    server.createContext(
        "/metrics",
        exchange -> {
          StringBuilder text = new StringBuilder();
          COUNTERS.forEach(
              (k, v) ->
                  text.append("detectbridge_search_writer_")
                      .append(k)
                      .append("_total ")
                      .append(v.sum())
                      .append('\n'));
          text.append("detectbridge_search_writer_backpressured ")
              .append(STATE.get().equals("BACKPRESSURED") ? 1 : 0)
              .append('\n');
          long blocked = BLOCKED_SINCE.get();
          text.append("detectbridge_search_writer_blocked_seconds ")
              .append(blocked == 0 ? 0 : (System.nanoTime() - blocked) / 1_000_000_000.0)
              .append('\n');
          for (String topic : Projection.TOPICS)
            text.append("detectbridge_search_writer_lag{topic=\"")
                .append(topic)
                .append("\"} ")
                .append(LAG.containsKey(topic) ? LAG.get(topic).toString() : "NaN")
                .append('\n');
          text.append("detectbridge_search_writer_lag_observation_age_seconds ")
              .append(
                  LAG_AT.get() == 0
                      ? "NaN"
                      : Double.toString((System.nanoTime() - LAG_AT.get()) / 1_000_000_000.0))
              .append('\n');
          byte[] body = text.toString().getBytes(StandardCharsets.UTF_8);
          exchange.getResponseHeaders().set("Content-Type", "text/plain; version=0.0.4");
          exchange.sendResponseHeaders(200, body.length);
          try (var out = exchange.getResponseBody()) {
            out.write(body);
          }
        });
    server.start();
    return server;
  }

  static Map<TopicPartition, Long> rewindOffsets(
      ConsumerRecords<byte[], byte[]> records, Set<TopicPartition> assigned) {
    Map<TopicPartition, Long> result = new HashMap<>();
    for (var part : records.partitions())
      if (assigned.contains(part))
        result.put(
            part,
            records.records(part).stream().mapToLong(ConsumerRecord::offset).min().orElseThrow());
    return result;
  }

  static void maintenancePoll(KafkaConsumer<byte[], byte[]> consumer) {
    consumer.pause(consumer.assignment());
    var records = consumer.poll(Duration.ofMillis(200));
    rewindOffsets(records, consumer.assignment()).forEach(consumer::seek);
  }

  static <T> T await(
      Future<T> operation,
      KafkaConsumer<byte[], byte[]> consumer,
      AtomicLong epoch,
      long startEpoch)
      throws Exception {
    long deadline = System.nanoTime() + Duration.ofSeconds(35).toNanos();
    try {
      while (!operation.isDone()) {
        if (!RUNNING.get()
            || System.nanoTime() > deadline
            || (STOP_REQUESTED.get() && System.nanoTime() > STOP_DEADLINE.get())) {
          operation.cancel(true);
          throw new SearchClient.Failure(
              RUNNING.get() && !STOP_REQUESTED.get()
                  ? SearchClient.Kind.FATAL
                  : SearchClient.Kind.RETRY,
              "operation_interrupted_or_timed_out");
        }
        maintenancePoll(consumer);
      }
      T value = operation.get();
      if (epoch.get() != startEpoch) throw new Reassigned();
      return value;
    } catch (ExecutionException ex) {
      if (ex.getCause() instanceof SearchClient.Failure f) throw f;
      if (ex.getCause() instanceof IllegalStateException)
        throw new SearchClient.Failure(
            SearchClient.Kind.FATAL, "source_identity_or_policy_changed");
      throw new SearchClient.Failure(SearchClient.Kind.RETRY, "dependency_unavailable");
    }
  }

  static final class MembershipSignal implements ConsumerRebalanceListener {
    final AtomicBoolean joined = new AtomicBoolean();
    final AtomicInteger assigned = new AtomicInteger(-1);

    public void onPartitionsRevoked(Collection<TopicPartition> parts) {}

    public void onPartitionsAssigned(Collection<TopicPartition> parts) {
      assigned.set(parts.size());
      joined.set(true);
    }
  }

  static final class Reassigned extends RuntimeException {}

  static void serve(Path directory) throws Exception {
    JsonNode config =
        Json.MAPPER.readTree(Files.readAllBytes(directory.resolve("configuration.json")));
    var projection = new Projection(config);
    projection.require("configuration", config);
    if (!Json.sha(Files.readAllBytes(directory.resolve("writer-password")))
            .equals(config.get("password_sha256").asString())
        || !Json.sha(Files.readAllBytes(directory.resolve("ca.pem")))
            .equals(config.get("ca_sha256").asString()))
      throw new IllegalStateException("credential_changed");
    Bootstrap.kafka(config, false);
    var props = Broker.properties("kafka:9092");
    props.put("group.id", config.get("consumer_group").asString());
    props.put("enable.auto.commit", "false");
    props.put("auto.offset.reset", "none");
    props.put("key.deserializer", "org.apache.kafka.common.serialization.ByteArrayDeserializer");
    props.put("value.deserializer", "org.apache.kafka.common.serialization.ByteArrayDeserializer");
    props.put("max.poll.records", "100");
    props.put("fetch.max.bytes", "4194304");
    props.put("max.partition.fetch.bytes", "2097152");
    props.put("max.poll.interval.ms", "300000");
    props.put("allow.auto.create.topics", "false");
    var epoch = new AtomicLong();
    var stopped = new CountDownLatch(1);
    Runtime.getRuntime()
        .addShutdownHook(
            new Thread(
                () -> {
                  STOP_DEADLINE.set(System.nanoTime() + Duration.ofSeconds(15).toNanos());
                  STOP_REQUESTED.set(true);
                  try {
                    stopped.await(30, TimeUnit.SECONDS);
                  } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                  }
                }));
    HttpServer server = server();
    ExecutorService executor =
        new ThreadPoolExecutor(1, 1, 0, TimeUnit.MILLISECONDS, new ArrayBlockingQueue<>(1));
    var consumer = new KafkaConsumer<byte[], byte[]>(props);
    var producer = new KafkaProducer<byte[], byte[]>(Broker.producerProperties("kafka:9092"));
    try (var search = SearchClient.runtime(directory)) {
      search.verify(config);
      consumer.subscribe(
          Projection.TOPICS,
          new ConsumerRebalanceListener() {
            public void onPartitionsRevoked(Collection<TopicPartition> parts) {
              epoch.incrementAndGet();
            }

            public void onPartitionsAssigned(Collection<TopicPartition> parts) {
              if (parts.isEmpty()) {
                epoch.incrementAndGet();
                return;
              }
              var committed = consumer.committed(new HashSet<>(parts));
              for (var part : parts) {
                var value = committed.get(part);
                if (value == null)
                  throw new SearchClient.Failure(
                      SearchClient.Kind.FATAL, "missing_committed_offset");
                consumer.seek(part, value.offset());
              }
              consumer.pause(parts);
              epoch.incrementAndGet();
            }
          });
      Window window = null;
      long windowEpoch = 0;
      int attempts = 0;
      long next = 0;
      while (RUNNING.get()) {
        try {
          if (STOP_REQUESTED.get() && (window == null || System.nanoTime() > STOP_DEADLINE.get()))
            break;
          lag(consumer);
          if (window == null) {
            consumer.resume(consumer.assignment());
            var polled = consumer.poll(Duration.ofMillis(200));
            if (!consumer.assignment().isEmpty()) state("READY");
            if (polled.isEmpty()) continue;
            List<ConsumerRecord<byte[], byte[]>> records = new ArrayList<>();
            polled.forEach(records::add);
            consumer.pause(consumer.assignment());
            window = new Window(records, config, projection, Main::metric);
            windowEpoch = epoch.get();
            attempts = 0;
            next = 0;
          }
          if (epoch.get() != windowEpoch) {
            window = null;
            continue;
          }
          if (System.nanoTime() < next) {
            maintenancePoll(consumer);
            continue;
          }
          Window current = window;
          await(
              executor.submit(
                  () -> {
                    search.verify(config);
                    if (!current.complete())
                      current.step(
                          search,
                          (location, value, category) -> {
                            var failure = projection.failure(location, value, category);
                            try {
                              producer
                                  .send(
                                      new ProducerRecord<>(
                                          Projection.FAILURES,
                                          failure
                                              .get("failure_id")
                                              .toString()
                                              .getBytes(StandardCharsets.UTF_8),
                                          Json.bytes(failure)))
                                  .get(30, TimeUnit.SECONDS);
                            } catch (Exception ex) {
                              throw new SearchClient.Failure(
                                  SearchClient.Kind.RETRY, "failure_topic_unavailable");
                            }
                          });
                    if (current.complete()) {
                      search.verify(config);
                      Bootstrap.kafka(config, false);
                    }
                    return true;
                  }),
              consumer,
              epoch,
              windowEpoch);
          attempts = 0;
          REASON.set("none");
          state("READY");
          if (window.complete()) {
            try {
              consumer.commitSync(window.offsets(), Duration.ofSeconds(5));
              metric("committed_windows", 1);
              window = null;
            } catch (KafkaException ex) {
              metric("commit_failures", 1);
              throw new SearchClient.Failure(SearchClient.Kind.RETRY, "offset_commit_failed");
            }
          }
        } catch (Reassigned ex) {
          window = null;
          metric("rebalances", 1);
        } catch (SearchClient.Failure ex) {
          if (ex.kind == SearchClient.Kind.FATAL) throw ex;
          attempts++;
          metric("retries", 1);
          REASON.set(ex.category);
          state("BACKPRESSURED");
          long seconds =
              ex.kind == SearchClient.Kind.BLOCK || attempts >= 5
                  ? 30
                  : Math.min(30, 1L << (attempts - 1));
          double jitter = ThreadLocalRandom.current().nextDouble(0.8, 1.2);
          double delay =
              ex.kind == SearchClient.Kind.BLOCK || attempts >= 5
                  ? 30.0
                  : Math.min(30.0, seconds * jitter);
          next = System.nanoTime() + (long) (delay * 1_000_000_000L);
        } catch (org.apache.kafka.common.errors.OffsetOutOfRangeException
            | org.apache.kafka.clients.consumer.NoOffsetForPartitionException ex) {
          throw new IllegalStateException("missing_or_expired_offset");
        } catch (org.apache.kafka.common.KafkaException ex) {
          Throwable cause = ex;
          while (cause != null) {
            if (cause instanceof SearchClient.Failure f && f.kind == SearchClient.Kind.FATAL)
              throw f;
            cause = cause.getCause();
          }
          metric("kafka_errors", 1);
          state("BACKPRESSURED");
          REASON.set("kafka_unavailable");
          Thread.sleep(1000);
        }
      }
      state("STOPPING");
    } finally {
      RUNNING.set(false);
      executor.shutdownNow();
      try {
        producer.close(Duration.ofSeconds(5));
      } finally {
        try {
          consumer.close(Duration.ofSeconds(5));
        } finally {
          server.stop(0);
          stopped.countDown();
        }
      }
    }
  }

  static String failurePolicy(String requested) {
    return switch(requested) {
      case "block" -> "1";
      case "healthy" -> Broker.TOPIC_CONFIG.get("max.message.bytes");
      default -> throw new IllegalArgumentException("fault_scope");
    };
  }

  static JsonNode injection(byte[] bytes) {
    if(bytes.length>6*1024*1024) throw new IllegalArgumentException("injection_limit");
    var factory=tools.jackson.core.json.JsonFactory.builder()
        .enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
        .streamReadConstraints(tools.jackson.core.StreamReadConstraints.builder()
            .maxStringLength(4*1024*1024).maxNestingDepth(8).maxNumberLength(128).build()).build();
    return tools.jackson.databind.json.JsonMapper.builder(factory)
        .enable(tools.jackson.databind.DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build().readTree(bytes);
  }

  // Closed first-party diagnostic state. Never retain input values or exception text.
  static final class PolicyTrace {
    String intent = "unavailable", phase = "parse_intent", alter = "not_started";
    String readback = "not_started", observed = "not_observed", known = "none";
    String failure = "none", close = "not_started";
    Boolean matches;

    void failed(Exception ex) {
      if (!failure.equals("none")) return;
      failure = ex instanceof java.util.concurrent.TimeoutException ? "timeout"
          : ex instanceof java.util.concurrent.ExecutionException ? "execution"
          : ex instanceof IllegalStateException ? "illegal_state"
          : ex instanceof IllegalArgumentException ? "illegal_argument" : "other";
      if (known.equals("none")) known = "unclassified";
    }

    Map<String, Object> snapshot() {
      var value = new LinkedHashMap<String, Object>();
      value.put("version", "1.0.0"); value.put("operation", "failure_policy");
      value.put("intent", intent); value.put("phase", phase);
      value.put("alter_state", alter); value.put("readback_state", readback);
      value.put("observed_policy", observed); value.put("readback_matches_intent", matches);
      value.put("known_throw", known); value.put("failure_type", failure);
      value.put("close_state", close);
      return value;
    }
  }

  static final class PolicyAdmin implements AutoCloseable {
    final org.apache.kafka.clients.admin.Admin admin;
    final PolicyTrace trace;
    PolicyAdmin(org.apache.kafka.clients.admin.Admin admin, PolicyTrace trace) {
      this.admin = admin; this.trace = trace;
    }
    public void close() {
      trace.close = "entered";
      if (trace.failure.equals("none")) trace.phase = "admin_close";
      try {
        admin.close();
        trace.close = "closed";
      } catch (Exception ex) {
        trace.close = "failed";
        trace.failed(ex);
        throw ex;
      }
    }
  }

  static void configurePolicy(JsonNode input, PolicyTrace trace,
      java.util.function.Supplier<org.apache.kafka.clients.admin.Admin> factory,
      java.io.PrintStream output) throws Exception {
    try {
      String requested = input.path("value").asString();
      // Attribute only the own allowlist throw, never a foreign matching message.
      if (!requested.equals("block") && !requested.equals("healthy")) trace.known = "fault_scope";
      String value = failurePolicy(requested);
      trace.intent = requested;
      trace.phase = "admin_create";
      try (var owned = new PolicyAdmin(factory.get(), trace)) {
        try {
          var admin = owned.admin;
          var resource = new org.apache.kafka.common.config.ConfigResource(
              org.apache.kafka.common.config.ConfigResource.Type.TOPIC, Projection.FAILURES);
          trace.phase = "alter_submit";
          var alteration = admin.incrementalAlterConfigs(Map.of(resource, List.of(
              new org.apache.kafka.clients.admin.AlterConfigOp(
                  new org.apache.kafka.clients.admin.ConfigEntry("max.message.bytes", value),
                  org.apache.kafka.clients.admin.AlterConfigOp.OpType.SET))));
          trace.alter = "submitted";
          trace.phase = "alter_wait";
          alteration.all().get(15, TimeUnit.SECONDS);
          trace.alter = "acknowledged";
          long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(15);
          while (true) {
            trace.phase = "describe_submit";
            var description = admin.describeConfigs(List.of(resource));
            trace.readback = "submitted";
            trace.phase = "describe_wait";
            var configs = description.all().get(Math.max(0L, deadline - System.nanoTime()), TimeUnit.NANOSECONDS);
            trace.readback = "received";
            trace.phase = "readback_compare";
            var config = configs.get(resource);
            trace.observed = config == null ? "missing_resource" : "missing_entry";
            var entry = config.get("max.message.bytes");
            trace.observed = entry == null ? "missing_entry" : "null_value";
            var actual = entry.value();
            if (actual != null) {
              trace.observed = actual.equals("1") ? "block"
                  : actual.equals(Broker.TOPIC_CONFIG.get("max.message.bytes")) ? "healthy" : "other";
              trace.matches = actual.equals(value);
            }
            if (actual.equals(value)) break;
            // After the controller ACK, a broker can still describe the previous policy.
            // Repeat only this read and only for the other known policy.
            if (trace.observed.equals("other") || deadline - System.nanoTime() <= TimeUnit.MILLISECONDS.toNanos(100)) {
              trace.known = "fault_readback";
              throw new IllegalStateException("fault_readback");
            }
            TimeUnit.MILLISECONDS.sleep(100);
          }
          output.println("{\"status\":\"configured\"}");
        } catch (Exception ex) {
          trace.failed(ex);
          throw ex;
        }
      }
      trace.phase = "completed";
    } catch (Exception ex) {
      trace.failed(ex);
      throw ex;
    }
  }

  static Map<String, Object> failureDetail(Exception ex, PolicyTrace trace) {
    String category = ex instanceof SearchClient.Failure f ? f.category : "writer_failed";
    if (ex instanceof IllegalStateException
        && ex.getMessage() != null
        && Set.of(
                "membership_assignment_timeout",
                "writer_role_drift",
                "writer_user_drift",
                "writer_role_mapping_drift",
                "template_drift",
                "index_mapping_drift",
                "alias_drift",
                "topic_topology_changed",
                "topic_policy_changed",
                "topic_recreated",
                "kafka_cluster_changed",
                "writer_group_active",
                "partial_group_offsets_require_review",
                "writer_role_missing",
                "writer_user_missing",
                "writer_mapping_missing",
                "template_missing",
                "index_missing",
                "alias_read_failed")
            .contains(ex.getMessage())) category = ex.getMessage();
    var detail = new LinkedHashMap<String, Object>();
    detail.put("status", "failed"); detail.put("category", category);
    detail.put("reason_type", ex.getClass().getSimpleName());
    if (trace != null) {
      String reason = ex.getClass().getSimpleName();
      detail.put("reason_type", Set.of("IllegalStateException", "IllegalArgumentException",
          "NullPointerException", "ExecutionException", "TimeoutException", "InterruptedException",
          "KafkaException", "ConfigException", "IOException", "UncheckedIOException").contains(reason)
          ? reason : "unknown");
      trace.failed(ex);
      detail.put("failure_policy", trace.snapshot());
    }
    return detail;
  }

  public static void main(String[] args) {
    PolicyTrace policyTrace = args.length > 0 && args[0].equals("failure-policy") ? new PolicyTrace() : null;
    try {
      if (args.length != 2) throw new IllegalArgumentException("arguments");
      Path directory = Path.of(args[1]);
      switch (args[0]) {
        case "admin" ->
            System.out.println(
                Json.MAPPER.writeValueAsString(
                    Bootstrap.provision(
                        Json.MAPPER.readTree(Files.readAllBytes(directory.resolve("pending.json"))),
                        directory)));
        case "serve" -> serve(directory);
        case "inject-batch" -> {
          byte[] bytes = System.in.readNBytes(6*1024*1024+1);
          var input = injection(bytes);
          if (!input.isArray() || input.size() != 2)
            throw new IllegalArgumentException("batch_requires_two");
          var records = new ArrayList<ProducerRecord<byte[], byte[]>>();
          var configuration = Json.MAPPER.readTree(Files.readAllBytes(directory.resolve("configuration.json")));
          for (var item : input) {
            String topic = item.get("topic").asString();
            if (!Projection.TOPICS.contains(topic)) throw new IllegalArgumentException("injection_scope");
            byte[] key = item.get("key").isNull() ? null : Base64.getDecoder().decode(item.get("key").asString());
            byte[] value = item.get("value").isNull() ? null : Base64.getDecoder().decode(item.get("value").asString());
            if ((key != null && key.length > 1024) || (value != null && value.length > 2*Json.MAX_VALUE))
              throw new IllegalArgumentException("injection_value_limit");
            var record = new ProducerRecord<byte[],byte[]>(topic, 0, key, value);
            if (!topic.equals(Projection.FAILURES)) record.headers().add("detectbridge.runtime.binding",
                configuration.get("integration_binding").asString().getBytes(StandardCharsets.UTF_8));
            records.add(record);
          }
          var props = Broker.producerProperties("kafka:9092");
          props.put("linger.ms", "5000");
          props.put("batch.size", "65536");
          var producer = new KafkaProducer<byte[], byte[]>(props);
          try {
            var sent = new ArrayList<Future<RecordMetadata>>();
            for (var record : records) sent.add(producer.send(record));
            producer.flush();
            List<Object> receipts = new ArrayList<>();
            for (var future : sent) {
              var metadata = future.get(30, TimeUnit.SECONDS);
              receipts.add(Map.of("partition", metadata.partition(), "offset", metadata.offset()));
            }
            System.out.println(
                Json.MAPPER.writeValueAsString(
                    Map.of("status", "acknowledged", "receipts", receipts)));
          } finally {
            producer.close(Duration.ofSeconds(5));
          }
        }
        case "read-failures" -> {
          var props=Broker.properties("kafka:9092");
          props.put("key.deserializer","org.apache.kafka.common.serialization.ByteArrayDeserializer");
          props.put("value.deserializer","org.apache.kafka.common.serialization.ByteArrayDeserializer");
          props.put("enable.auto.commit","false"); props.put("auto.offset.reset","none"); props.put("max.poll.records","100");
          try(var consumer=new KafkaConsumer<byte[],byte[]>(props)) {
            var part=new TopicPartition(Projection.FAILURES,0); consumer.assign(List.of(part)); consumer.seek(part,0);
            long end=consumer.endOffsets(List.of(part),Duration.ofSeconds(10)).get(part);
            if(end>100)throw new IllegalArgumentException("failure_read_limit");
            List<Object> records=new ArrayList<>(); int bytes=0;
            long deadline=System.nanoTime()+Duration.ofSeconds(20).toNanos();
            while(consumer.position(part)<end) {
              if(System.nanoTime()>deadline) throw new IllegalStateException("failure_read_timeout");
              for(var record:consumer.poll(Duration.ofMillis(200))) {
                if(record.offset()>=end)break;
                if(record.key()==null||record.value()==null)throw new IllegalStateException("failure_read_shape");
                bytes+=record.key().length+record.value().length;
                if(bytes>2*Json.MAX_VALUE)throw new IllegalArgumentException("failure_read_limit");
                records.add(Map.of("offset",record.offset(),"key",Base64.getEncoder().encodeToString(record.key()),
                    "value",Base64.getEncoder().encodeToString(record.value())));
              }
            }
            System.out.println(Json.MAPPER.writeValueAsString(Map.of("records",records)));
          }
        }
        case "failure-policy" -> {
          var input=Json.read(System.in.readNBytes(1025));
          configurePolicy(input, policyTrace,
              () -> org.apache.kafka.clients.admin.Admin.create(Broker.properties("kafka:9092")),
              System.out);
          System.err.println(Json.MAPPER.writeValueAsString(
              Map.of("status", "diagnostic", "failure_policy", policyTrace.snapshot())));
        }
        case "membership" -> {
          var config =
              Json.MAPPER.readTree(Files.readAllBytes(directory.resolve("configuration.json")));
          var props = Broker.properties("kafka:9092");
          props.put("group.id", config.get("consumer_group").asString());
          props.put("client.id", "zzzz-writer-membership-check");
          props.put(
              "partition.assignment.strategy", "org.apache.kafka.clients.consumer.RangeAssignor");
          props.put("enable.auto.commit", "false");
          props.put("auto.offset.reset", "none");
          props.put("max.poll.records", "1");
          props.put("fetch.max.bytes", "4194304");
          props.put("max.partition.fetch.bytes", "2097152");
          props.put(
              "key.deserializer", "org.apache.kafka.common.serialization.ByteArrayDeserializer");
          props.put(
              "value.deserializer", "org.apache.kafka.common.serialization.ByteArrayDeserializer");
          var consumer = new KafkaConsumer<byte[], byte[]>(props);
          var membership = new MembershipSignal();
          try {
            consumer.subscribe(Projection.TOPICS, membership);
            long deadline = System.nanoTime() + Duration.ofSeconds(20).toNanos();
            while (!membership.joined.get() && System.nanoTime() < deadline)
              consumer.poll(Duration.ofMillis(200));
            if (!membership.joined.get())
              throw new IllegalStateException("membership_assignment_timeout");
            long hold = System.nanoTime() + Duration.ofSeconds(5).toNanos();
            while (System.nanoTime() < hold) consumer.poll(Duration.ofMillis(200));
          } finally {
            consumer.close(Duration.ofSeconds(5));
          }
          System.out.println(
              Json.MAPPER.writeValueAsString(
                  Map.of(
                      "status",
                      "membership_checked",
                      "assigned_partitions",
                      membership.assigned.get())));
        }
        case "probe" -> {
          byte[] bytes = System.in.readNBytes(65537);
          if (bytes.length > 65536) throw new IllegalArgumentException("probe_limit");
          var request = Json.read(bytes);
          try (var client = SearchClient.runtime(directory)) {
            var response =
                client.request(
                    request.get("method").asString(),
                    request.get("path").asString(),
                    request.has("ndjson")
                        ? request.get("ndjson").asString().getBytes(StandardCharsets.UTF_8)
                        : request.has("body") ? Json.bytes(request.get("body")) : null);
            System.out.println(
                Json.MAPPER.writeValueAsString(
                    Map.of("status", response.status(), "body", response.body())));
          } catch (SearchClient.Failure ex) {
            if (ex.category.equals("permission_denied")
                || ex.category.equals("authentication_failed"))
              System.out.println(
                  Json.MAPPER.writeValueAsString(
                      Map.of(
                          "status",
                          ex.category.equals("permission_denied") ? 403 : 401,
                          "body",
                          Map.of())));
            else throw ex;
          }
        }
        default -> throw new IllegalArgumentException("unsupported_command");
      }
    } catch (Exception ex) {
      STATE.set("FATAL");
      System.err.println(Json.MAPPER.writeValueAsString(failureDetail(ex, policyTrace)));
      System.exit(1);
    }
  }
}
