import SwiftUI
import BodyXCore

struct AskView: View {
    @EnvironmentObject private var app: AppModel
    @State private var input = ""
    @State private var thread: [Turn] = []
    @State private var thinking = false
    @State private var engine: AskEngine?

    struct Turn: Identifiable {
        let id = UUID()
        let question: String
        var answer: AskAnswer?
    }

    private let suggestions = [
        "Which exercise works the upper chest most?",
        "What works the side of my shoulders?",
        "Squat or hip thrust for glutes?",
        "Why do seated leg curls work so well?"
    ]

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 16) {
                        HStack(spacing: 6) {
                            Image(systemName: AskEngine.onDeviceModelAvailable ? "lock.fill" : "books.vertical.fill")
                            Text(AskEngine.onDeviceModelAvailable ? "Runs on your iPhone. Answers cite the library." : "Answers come straight from the BodyX library.")
                        }
                        .font(Theme.text(12)).foregroundStyle(Theme.soft)

                        if thread.isEmpty {
                            VStack(alignment: .leading, spacing: 8) {
                                Text("Ask about any muscle or lift").font(Theme.display(19))
                                ForEach(suggestions, id: \.self) { s in
                                    Button { ask(s) } label: {
                                        Text(s).font(Theme.text(14)).padding(.horizontal, 14).padding(.vertical, 10)
                                            .background(Theme.raise, in: Capsule())
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        }
                        ForEach(thread) { turn in
                            VStack(alignment: .leading, spacing: 10) {
                                HStack {
                                    Spacer(minLength: 40)
                                    Text(turn.question)
                                        .font(Theme.text(15))
                                        .padding(12)
                                        .background(Theme.raiseMore, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                                }
                                if let a = turn.answer { AnswerCard(answer: a) }
                            }
                            .id(turn.id)
                        }
                        if thinking {
                            HStack(spacing: 8) { ProgressView(); Text("Reading the library…").font(Theme.text(13)) }
                                .foregroundStyle(Theme.soft)
                        }
                    }
                    .padding(18)
                }
                .onChange(of: thread.count) { _, _ in
                    if let last = thread.last { withAnimation { proxy.scrollTo(last.id, anchor: .top) } }
                }
            }
            .page()
            .safeAreaInset(edge: .bottom) { composer }
            .navigationTitle("Ask BodyX")
            .atlasPages()
        }
        .environment(\.embedsBody, true)
    }

    private var composer: some View {
        HStack(spacing: 8) {
            TextField("Ask about a muscle or exercise…", text: $input)
                .textFieldStyle(.plain)
                .submitLabel(.send)
                .onSubmit { ask(input) }
                .padding(.leading, 16)
                .frame(height: 48)
            Button { ask(input) } label: {
                Image(systemName: "arrow.up").font(.system(size: 16, weight: .bold)).frame(width: 40, height: 40)
                    .background(Theme.raiseMore, in: Circle()).lit(true, in: Circle())
            }
            .disabled(input.trimmingCharacters(in: .whitespaces).isEmpty || thinking)
            .accessibilityLabel("Send")
            .padding(.trailing, 4)
        }
        .panel(26)
        .padding(.horizontal, 14)
        .padding(.bottom, 6)
    }

    private func ask(_ q: String) {
        let question = q.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !question.isEmpty, let library = app.library, let index = app.searchIndex else { return }
        if engine == nil { engine = AskEngine(library: library, index: index, catalog: app.catalog) }
        input = ""
        thread.append(Turn(question: question))
        thinking = true
        let engine = engine
        Task { @MainActor in
            let a = await engine?.answer(question)
            thinking = false
            if let a, let i = thread.indices.last {
                thread[i].answer = a
                let ids = a.targets.flatMap { app.structureIds(forTarget: $0.id) }
                if !ids.isEmpty { app.light(ids) }
            }
        }
    }
}

struct AnswerCard: View {
    @EnvironmentObject private var app: AppModel
    let answer: AskAnswer

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(answer.text).font(Theme.text(15)).lineSpacing(2)
            ForEach(answer.exercises) { e in
                NavigationLink(value: e) {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(e.name).font(Theme.text(14.5, .semibold)).foregroundStyle(Theme.ink)
                            Text(e.equipmentLabel).font(Theme.text(12)).foregroundStyle(Theme.soft)
                        }
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 12)).foregroundStyle(Theme.soft)
                    }
                    .padding(10)
                    .background(Theme.raise, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                }
                .buttonStyle(.plain)
            }
            if !answer.studies.isEmpty {
                Text("\(answer.studies.count) studies: \(answer.studies.map { "\($0.authors.components(separatedBy: ",").first ?? $0.authors) \($0.year)" }.joined(separator: "; "))")
                    .font(Theme.text(11.5)).foregroundStyle(Theme.soft)
            }
            if !answer.usedOnDeviceModel {
                Text("Library answer (on-device model unavailable on this iPhone).").font(Theme.text(11)).foregroundStyle(Theme.soft)
            }
        }
        .card()
    }
}
