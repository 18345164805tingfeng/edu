from fastapi import APIRouter
from sqlalchemy import select

from knowledge_core.api.dependencies import SessionDep
from knowledge_core.api.schemas import CourseResponse, SubjectListResponse, SubjectResponse
from knowledge_core.models.taxonomy import Course, Subject

router = APIRouter(prefix="/subjects")


@router.get("", response_model=SubjectListResponse)
async def list_subjects_route(session: SessionDep) -> SubjectListResponse:
    subjects = list(
        await session.scalars(
            select(Subject).where(Subject.archived_at.is_(None)).order_by(Subject.name.asc())
        )
    )
    courses = list(
        await session.scalars(
            select(Course).where(Course.archived_at.is_(None)).order_by(Course.name.asc())
        )
    )
    by_subject: dict[object, list[Course]] = {}
    for course in courses:
        by_subject.setdefault(course.subject_id, []).append(course)
    return SubjectListResponse(
        items=[
            SubjectResponse(
                id=subject.id,
                slug=subject.slug,
                name=subject.name,
                courses=[
                    CourseResponse(id=course.id, slug=course.slug, name=course.name)
                    for course in by_subject.get(subject.id, [])
                ],
            )
            for subject in subjects
        ]
    )
