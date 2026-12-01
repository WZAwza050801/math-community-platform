import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:community_app/account_draft_store.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final origin = const String.fromEnvironment(
    'COMMUNITY_ORIGIN',
    defaultValue: 'http://127.0.0.1:8000',
  );
  runApp(BootstrapApp(origin: origin));
}

class BootstrapApp extends StatelessWidget {
  const BootstrapApp({super.key, required this.origin});

  final String origin;

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<DemoBundle>(
      future: DemoBundle.loadAsset(),
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return MaterialApp(
            home: Scaffold(
              body: Center(child: Text('夹具未能加载：${snapshot.error}')),
            ),
          );
        }
        if (!snapshot.hasData) {
          return const MaterialApp(
            home: Scaffold(body: Center(child: CircularProgressIndicator())),
          );
        }
        final draftStore = ReplyDraftStore();
        return CommunityApp(
          bundle: snapshot.data!,
          api: CommunityApi(origin: origin, replyDraftStore: draftStore, accountDraftStore: AccountDraftStore(draftStore)),
        );
      },
    );
  }
}
