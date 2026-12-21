package dev.notebook.app.notes.data.local

import dev.notebook.app.notes.domain.Note
import dev.notebook.app.notes.domain.NotesRepository
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

class RoomNotesRepository(private val noteDao: NoteDao) : NotesRepository {
    override fun observeNotes(): Flow<List<Note>> =
        noteDao.observeNotes().map { notes -> notes.map(NoteEntity::toNote) }

    override suspend fun getNote(id: String): Note? = noteDao.getNote(id)?.toNote()

    override suspend fun save(id: String, title: String, body: String) {
        noteDao.upsert(
            NoteEntity(
                id = id,
                title = title,
                body = body,
                updatedAt = System.currentTimeMillis(),
                pendingSync = true,
            ),
        )
    }
}