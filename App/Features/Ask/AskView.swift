import SwiftUI
import UIKit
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
        "Shoulder-friendly way to grow my upper chest?",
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
                        .font(.system(size: 12)).foregroundStyle(Theme.secondaryText)

                        if thread.isEmpty {
                            VStack(alignment: .leading, spacing: 8) {
                                Text("Ask about any muscle or lift").font(Theme.display(28))
                                ForEach(suggestions, id: \.self) { s in
                                    Button { ask(s) } label: {
                                        Text(s).font(.system(size: 14)).padding(.horizontal, 14).padding(.vertical, 10)
                                            .background(Color.white, in: Capsule())
                                            .overlay(Capsule().stroke(Theme.ink.opacity(0.1)))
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
                                        .font(.system(size: 15))
                                        .padding(12)
                                        .background(Theme.ink, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                                        .foregroundStyle(.white)
                                }
                                if let a = turn.answer { AnswerCard(answer: a) }
                            }
                            .id(turn.id)
                        }
                        if thinking {
                            HStack(spacing: 8) { ProgressView(); Text("Reading the library…").font(.system(size: 13)) }
                                .foregroundStyle(Theme.secondaryText)
                        }
                    }
                    .padding(18)
                }
                .onChange(of: thread.count) { _, _ in
                    if let last = thread.last { withAnimation { proxy.scrollTo(last.id, anchor: .top) } }
                }
            }
            .background(Theme.plaster.ignoresSafeArea())
            .safeAreaInset(edge: .bottom) { composer }
            .navigationTitle("Ask BodyX")
            .navigationDestination(for: Exercise.self) { ExerciseDetailView(exercise: $0, embedsSculpture: true) }
        }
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
                    .background(Theme.ink, in: Circle()).foregroundStyle(.white)
            }
            .disabled(input.trimmingCharacters(in: .whitespaces).isEmpty || thinking)
            .accessibilityLabel("Send")
            .padding(.trailing, 4)
        }
        .glassSurface(cornerRadius: 26)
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
                if !ids.isEmpty {
                    var map: [String: UIColor] = [:]
                    for id in ids { map[id] = Theme.uiEmber }
                    app.sculpture.setTints(map)
                }
            }
        }
    }
}

struct AnswerCard: View {
    @EnvironmentObject private var app: AppModel
    let answer: AskAnswer

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(answer.text).font(.system(size: 15)).lineSpacing(2)
            ForEach(answer.exercises) { e in
                NavigationLink(value: e) {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(e.name).font(.system(size: 14.5, weight: .semibold)).foregroundStyle(Theme.ink)
                            Text(e.equipmentLabel).font(.system(size: 12)).foregroundStyle(Theme.secondaryText)
                        }
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 12)).foregroundStyle(Theme.secondaryText)
                    }
                    .padding(10)
                    .background(Theme.plaster, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                }
                .buttonStyle(.plain)
            }
            if !answer.studies.isEmpty {
                Text("\(answer.studies.count) studies · \(answer.studies.map { "\($0.authors.components(separatedBy: ",").first ?? $0.authors) \($0.year)" }.joined(separator: "; "))")
                    .font(.system(size: 11.5)).foregroundStyle(Theme.secondaryText)
            }
            if !answer.usedOnDeviceModel {
                Text("Library answer (on-device model unavailable on this iPhone).").font(.system(size: 11)).foregroundStyle(Theme.secondaryText)
            }
        }
        .card()
    }
}
