import org.triplebit.sdk.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import static org.triplebit.sdk.StagedTransactionException.Phase.*;

public class InstalledStaged {
    static final String OWNER=System.getenv("TB_SYNTHETIC_OWNER"), OTHER=System.getenv("TB_SYNTHETIC_OTHER"),
            READ=System.getenv("TB_SYNTHETIC_READ"), SESSION="S".repeat(43);
    static final List<String> PARTS=List.of("INSERT DATA { <urn:java-staged-a> <urn:p> \"staged\" };\n",
            "INSERT DATA { GRAPH <urn:java-staged-g> { <urn:java-staged-b> <urn:p> \"staged\" } }");
    interface Action { void run() throws Exception; }
    static void require(boolean ok) { if(!ok) throw new AssertionError("Staged contract mismatch"); }
    static void illegal(Action action) throws Exception {
        try { action.run(); } catch(IllegalArgumentException | IllegalStateException expected) { return; }
        throw new AssertionError("Expected local argument/concurrency rejection");
    }
    static void error(Class<? extends StagedTransactionException> kind, StagedUpdatePlan plan,
                      StagedTransactionException.Phase phase, Integer sequence, int status,
                      String code, Action call) throws Exception {
        try { call.run(); }
        catch(StagedTransactionException problem) {
            require(kind.isInstance(problem) && problem.phase()==phase && Objects.equals(sequence,problem.sequence())
                    && problem.requestId().equals(plan.requestId()) && problem.expectedVersion().equals(plan.expectedVersion())
                    && problem.scriptSha256().equals(plan.scriptSha256()) && (status<0 || status==problem.status())
                    && (code==null || code.equals(problem.causeCode())));
            require(Objects.equals(problem.writeOutcome(),phase==COMMIT
                    ? kind==StagedTransactionRejected.class?"not_committed":"unknown":null));
            for(String secret:List.of(OWNER,OTHER,READ,SESSION,PARTS.get(0)))
                require(!problem.toString().contains(secret));
            require(problem.getCause()==null);
            return;
        }
        throw new AssertionError("Expected typed staged failure");
    }
    static void state(StagedUpdatePlan p, StagedTransactionException.Phase phase, Integer index, Action call) throws Exception {
        error(StagedTransactionStateUnknown.class,p,phase,index,-1,null,call);
    }
    static void unknown(StagedUpdatePlan p,String cause,Action call) throws Exception {
        error(StagedTransactionOutcomeUnknown.class,p,COMMIT,null,-1,cause,call);
    }
    static void reject(StagedUpdatePlan p,StagedTransactionException.Phase phase,int status,String code,Action call) throws Exception {
        error(StagedTransactionRejected.class,p,phase,null,status,code,call);
    }
    static TripleBitClient client(String url,String bearer,String ca) throws Exception {
        URI uri=URI.create(url);
        return url.startsWith("https:")?TripleBitClient.withTlsToken(uri,Duration.ofSeconds(5),bearer,
                ca.equals("-")?null:Path.of(ca)):TripleBitClient.withToken(uri,Duration.ofSeconds(5),bearer);
    }
    static String hash(String text) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
    }
    static String manifest(StagedUpdatePlan plan,int n,boolean begin,String state,boolean submitted) throws Exception {
        String prefix=String.join("",PARTS.subList(0,n));
        return "{\"request_id\":\""+plan.requestId()+"\",\"expected_version\":\""+plan.expectedVersion()+
                "\",\"operations\":"+n+",\"script_sha256\":\""+hash(prefix)+"\",\"bytes\":"+
                prefix.getBytes(StandardCharsets.UTF_8).length+",\"state\":\""+state+"\",\"ever_submitted\":"+submitted+
                ",\"expires_in_ms\":290000"+(begin?",\"token\":\""+SESSION+"\"":"")+"}";
    }
    record Spec(byte[] response, boolean delay) {}
    static Spec reply(int status,String body,boolean cache,String extra,boolean delay) {
        byte[] bytes=body.getBytes(StandardCharsets.UTF_8);
        String headers="HTTP/1.1 "+status+" Test\r\nConnection: close\r\nX-TripleBit-API-Version: 1\r\n"
                +(cache?"Cache-Control: no-store\r\n":"")
                +(status==204?"":"Content-Type: application/json\r\nContent-Length: "+bytes.length+"\r\n")+extra+"\r\n";
        var payload=new ByteArrayOutputStream();
        payload.writeBytes(headers.getBytes(StandardCharsets.US_ASCII));payload.writeBytes(bytes);
        return new Spec(payload.toByteArray(),delay);
    }
    static Spec reply(int status,String body) {return reply(status,body,true,"",false);}
    record Request(String line,Map<String,String> headers,String body) {}
    // Strict local raw mock; writes one response per connection, no external I/O.
    static final class Peer implements AutoCloseable {
        final ServerSocket socket=new ServerSocket(0,16,InetAddress.getByName("127.0.0.1"));
        final BlockingQueue<Spec> specs=new LinkedBlockingQueue<>();
        final BlockingQueue<Request> requests=new LinkedBlockingQueue<>();
        final CountDownLatch delayed=new CountDownLatch(1), release=new CountDownLatch(1);
        final AtomicInteger count=new AtomicInteger();
        volatile Throwable failure;
        final Thread thread;
        Peer() throws IOException {
            thread=new Thread(()->{
                try {
                    while(!socket.isClosed()) {
                        try(Socket connection=socket.accept()) {
                            count.incrementAndGet();connection.setSoTimeout(5000);
                            var input=new BufferedInputStream(connection.getInputStream());
                            String first=readLine(input);var headers=new HashMap<String,String>();
                            for(String line;(line=readLine(input)).length()!=0;) {
                                int colon=line.indexOf(':');
                                headers.put(line.substring(0,colon).toLowerCase(Locale.ROOT),line.substring(colon+1).trim());
                            }
                            int len=Integer.parseInt(headers.getOrDefault("content-length","0"));
                            requests.add(new Request(first,headers,new String(input.readNBytes(len), StandardCharsets.UTF_8)));
                            Spec spec=specs.poll(5,TimeUnit.SECONDS);require(spec!=null);
                            if(spec.delay()) {delayed.countDown();require(release.await(5,TimeUnit.SECONDS));}
                            connection.getOutputStream().write(spec.response());
                        }
                    }
                } catch(SocketException closed) {if(!socket.isClosed())failure=closed;}
                catch(Throwable error){failure=error;}
            });
            thread.start();
        }
        static String readLine(InputStream in) throws IOException {
            var result=new ByteArrayOutputStream();
            for(int b;(b=in.read())!=-1;) {
                if(b==13) {if(in.read()!=10)throw new IOException("Bad frame");return result.toString(StandardCharsets.US_ASCII);}
                if(result.size()>16384)throw new IOException("Header bound");result.write(b);
            }
            throw new EOFException();
        }
        void expect(String method,String path,String body,Integer sequence) throws Exception {
            Request req=requests.poll(5,TimeUnit.SECONDS);require(req!=null && req.line().equals(method+" "+path+" HTTP/1.1"));
            require(req.body().equals(body) && ("Bearer "+OWNER).equals(req.headers().get("authorization")));
            require(Objects.equals(req.headers().get("x-triplebit-transaction-token"),path.equals("/v1/transactions")?null:SESSION));
            require(Objects.equals(req.headers().get("x-triplebit-transaction-sequence"),sequence==null?null:sequence.toString()));
        }
        String url(){return "http://127.0.0.1:"+socket.getLocalPort();}
        public void close() throws Exception {release.countDown();socket.close();thread.join(6000);require(!thread.isAlive()&&failure==null&&specs.isEmpty()&&requests.isEmpty());}
    }
    static void wire(StagedUpdatePlan plan) throws Exception {
        byte[] first={97};var values=new ArrayList<>(List.of(first,"轴".getBytes(StandardCharsets.UTF_8)));
        var copied=StagedUpdatePlan.fromBytes("2".repeat(32),"1-2",values);
        first[0]=98;values.clear();copied.fragments().get(0)[0]=99;
        require(copied.scriptSha256().equals(hash("a轴")) && copied.fragments().get(0)[0]==97);
        require(!plan.toString().contains("INSERT DATA"));
        for(String invalid:List.of("0-0","01-2","1-02","1-2\n","18446744073709551616-1","1-18446744073709551616"))
            illegal(()->StagedUpdatePlan.fromStrings(plan.requestId(),invalid,List.of("x")));
        for(List<String> invalid:List.of(List.<String>of(),List.of(""),List.of("\ud800"),List.of("a".repeat(65537)),
                Collections.nCopies(33,"a"),Collections.nCopies(17,"a".repeat(65536))))
            illegal(()->StagedUpdatePlan.fromStrings(plan.requestId(),plan.expectedVersion(),invalid));
        illegal(()->StagedUpdatePlan.fromBytes(plan.requestId(),plan.expectedVersion(),List.of(new byte[]{(byte)255})));
        illegal(()->StagedUpdatePlan.fromStrings("A".repeat(32),"1-2",List.of("a")));
        illegal(()->new TripleBitClient(URI.create("http://127.0.0.1:1")).beginStagedTransaction(plan));
        illegal(()->TripleBitClient.withToken(URI.create("http://localhost:1"),OWNER));
        illegal(()->TripleBitClient.withTlsToken(URI.create("https://127.0.0.2:1"),OWNER));

        try(var peer=new Peer()) {
            var writer=client(peer.url(),OWNER,"-");
            String begin="/v1/transactions",item=begin+"/"+plan.requestId();
            String beginBody="{\"request_id\":\""+plan.requestId()+"\",\"expected_version\":\""+plan.expectedVersion()+"\"}";
            String commitBody="{\"operations\":2,\"script_sha256\":\""+plan.scriptSha256()+"\"}";
            String m0=manifest(plan,0,true,"staging",false),m1=manifest(plan,1,false,"staging",false),
                    m2=manifest(plan,2,false,"staging",false);
            peer.specs.add(reply(201,m0));var tx=writer.beginStagedTransaction(plan);peer.expect("POST",begin,beginBody,null);
            require(tx.plan()==plan&&!tx.toString().contains(SESSION)&&!tx.toString().contains(OWNER));
            peer.specs.add(reply(200,m1));require(tx.append(0).operations()==1);peer.expect("POST",item+"/operations",PARTS.get(0),0);
            peer.specs.add(reply(200,m2));require(tx.append(1).operations()==2);peer.expect("POST",item+"/operations",PARTS.get(1),1);
            illegal(()->tx.append(2));illegal(()->writer.beginStagedTransaction(null));
            peer.specs.add(reply(200,m2,true,"",true));
            var pool=Executors.newSingleThreadExecutor();
            try {
                var future=pool.submit(()->tx.status());require(peer.delayed.await(5,TimeUnit.SECONDS));
                int before=peer.count.get();illegal(()->tx.append(0));require(peer.count.get()==before);
                peer.release.countDown();require(future.get(5,TimeUnit.SECONDS).operations()==2);
                peer.expect("GET",item,"",null);
            } finally {peer.release.countDown();pool.shutdownNow();}
            for(Spec bad:List.of(reply(201,m0.replace(SESSION,OWNER)),reply(201,m0.replace(SESSION,"bad")),
                    reply(201,m0.replace(plan.expectedVersion(),"2-3")),reply(201,m0.replace(hash(""),"0".repeat(64))),
                    reply(201,m0.replace("\"operations\":0","\"operations\":0.0")),
                    reply(201,m0.replace("\"operations\":0","\"operations\":-0")),
                    reply(201,m0.replace("\"operations\":0","\"operations\":0,\"operatio\\u006es\":0")),
                    reply(201,m0,true,"Content-Length: 0\r\n",false),
                    reply(201,m0,true,"X-TripleBit-API-Version: 1\r\n",false),
                    reply(201,m0,false,"",false),reply(302,"{}",true,"Location: http://127.0.0.1:1/"+SESSION+"\r\n",false))) {
                peer.specs.add(bad);state(plan,BEGIN,null,()->writer.beginStagedTransaction(plan));peer.expect("POST",begin,beginBody,null);
            }
            peer.specs.add(reply(200,m0));state(plan,APPEND,0,()->tx.append(0));peer.expect("POST",item+"/operations",PARTS.get(0),0);
            peer.specs.add(reply(404,"{\"code\":\"not_found\",\"message\":\""+SESSION+"\"}"));
            reject(plan,STATUS,404,"not_found",tx::status);peer.expect("GET",item,"",null);
            String busy="{\"code\":\"busy\",\"message\":\"service queue is full\"}";
            String stale="{\"code\":\"stale_write_catalog\",\"message\":\""+OWNER+"\",\"write_outcome\":\"not_committed\"}";
            peer.specs.add(reply(503,busy,false,"Retry-After: 1\r\n",false));
            reject(plan,COMMIT,503,"busy",tx::commit);peer.expect("POST",item+"/commit",commitBody,null);
            peer.specs.add(reply(409,stale));reject(plan,COMMIT,409,"stale_write_catalog",tx::commit);
            peer.expect("POST",item+"/commit",commitBody,null);
            for(Spec bad:List.of(new Spec(new byte[0],false),reply(204,"",true,"Content-Length: 1\r\n",false),
                    reply(204,"",true,"Content-Type: application/json\r\n",false),
                    reply(503,"{\"code\":\""+SESSION+"\",\"message\":\""+OWNER+"\",\"write_outcome\":\"unknown\"}"),
                    reply(503,busy,false,"",false),reply(307,"{}",true,"Location: https://127.0.0.1:1/"+SESSION+"\r\n",false),
                    reply(503,busy,true,"Content-Length: 8193\r\n",false))) {
                peer.specs.add(bad);unknown(plan,null,tx::commit);peer.expect("POST",item+"/commit",commitBody,null);
            }
            peer.specs.add(reply(409,stale));unknown(plan,"stale_write_catalog",tx::commit);peer.expect("POST",item+"/commit",commitBody,null);
            int before=peer.count.get();unknown(plan,"reconciliation_required",tx::rollback);require(peer.count.get()==before);
            for(int i=0;i<2;i++){peer.specs.add(reply(204,""));tx.commit();peer.expect("POST",item+"/commit",commitBody,null);}
            peer.specs.add(reply(200,manifest(plan,2,true,"frozen",true)));
            var prior=writer.beginStagedTransaction(plan);peer.expect("POST",begin,beginBody,null);
            peer.specs.add(reply(409,stale));unknown(plan,"stale_write_catalog",prior::commit);peer.expect("POST",item+"/commit",commitBody,null);
            peer.specs.add(reply(200,manifest(plan,2,true,"committing",true)));
            var inflight=writer.beginStagedTransaction(plan);peer.expect("POST",begin,beginBody,null);
            peer.specs.add(reply(503,"{\"code\":\"busy\",\"message\":\"transaction commit already in flight\"}",true,"Retry-After: 1\r\n",false));
            unknown(plan,"busy",inflight::commit);peer.expect("POST",item+"/commit",commitBody,null);
            peer.specs.add(reply(201,m0));var reconciled=writer.beginStagedTransaction(plan,true);peer.expect("POST",begin,beginBody,null);
            peer.specs.add(reply(409,stale));unknown(plan,"stale_write_catalog",reconciled::commit);peer.expect("POST",item+"/commit",commitBody,null);
            peer.specs.add(reply(201,m0));var discarded=writer.beginStagedTransaction(plan);peer.expect("POST",begin,beginBody,null);
            peer.specs.add(reply(204,""));discarded.rollback();peer.expect("DELETE",item,"",null);
        }
        System.out.println("Java staged exact immutable plan + malformed/known/unknown concurrent transport contract PASS");
    }
    public static void main(String[] args) throws Exception {
        String mode=args[0],url=args[1],ca=args[2];
        var plan=StagedUpdatePlan.fromStrings(args[4],args[3],PARTS);
        if(mode.equals("wire")) {wire(plan);return;}
        var writer=client(url,OWNER,ca);
        switch(mode) {
            case "unknown" -> state(plan,BEGIN,null,()->writer.beginStagedTransaction(plan));
            case "phase1" -> {
                var tx=writer.beginStagedTransaction(plan);require(tx.status().operations()==0);
                state(plan,APPEND,0,()->tx.append(0));require(tx.status().operations()==1);require(tx.append(0).operations()==1);
                var changed=StagedUpdatePlan.fromStrings(plan.requestId(),plan.expectedVersion(),List.of("INSERT DATA {}",PARTS.get(1)));
                state(changed,BEGIN,null,()->writer.beginStagedTransaction(changed));
                var other=client(url,OTHER,ca).beginStagedTransaction(plan);require(other.status().operations()==0);other.rollback();
                reject(plan,BEGIN,403,"forbidden",()->client(url,READ,ca).beginStagedTransaction(plan));
                require(tx.append(1).operations()==2);
                var reader=client(url,READ,ca);
                require(!reader.ask("ASK { <urn:java-staged-a> <urn:p> \"staged\" }"));
                unknown(plan,null,tx::commit);
                require(reader.ask("ASK { <urn:java-staged-a> <urn:p> \"staged\" }")
                        && reader.ask("ASK { GRAPH <urn:java-staged-g> { <urn:java-staged-b> <urn:p> \"staged\" } }"));
                unknown(plan,"reconciliation_required",tx::rollback);
                System.out.println("Java staged real lost append and commit acknowledgement, exact owner and visibility PASS");
            }
            case "recover" -> {
                var tx=writer.beginStagedTransaction(plan,true);require(tx.status().operations()==0);
                tx.append(0);tx.append(1);tx.commit();tx.commit();
                var stale=StagedUpdatePlan.fromStrings("9".repeat(32),plan.expectedVersion(),List.of("INSERT DATA { <urn:stale> <urn:p> <urn:o> }"));
                var fresh=writer.beginStagedTransaction(stale);fresh.append(0);reject(stale,COMMIT,409,"stale_write_catalog",fresh::commit);
                var prior=StagedUpdatePlan.fromBytes("8".repeat(32),plan.expectedVersion(),stale.fragments());
                var reconcile=writer.beginStagedTransaction(prior,true);reconcile.append(0);unknown(prior,"stale_write_catalog",reconcile::commit);
                System.out.println("Java staged real restart exact replay and attempt-only refusal PASS");
            }
            default -> throw new AssertionError("Unexpected fixture mode");
        }
    }
}
